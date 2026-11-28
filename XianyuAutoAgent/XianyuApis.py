import time
import os
import re
import shutil
import sys

import requests
from loguru import logger
from utils.xianyu_utils import generate_sign, redact, env_path as resolve_env_path


def resolve_browser_identity():
    """返回与生成 Cookie 的浏览器一致的 UA / Client Hint。

    Windows 本机优先读取 Chrome 注册表版本；服务器环境可通过
    XIANYU_CHROME_MAJOR 或 XIANYU_USER_AGENT 显式指定。两个请求头必须使用
    同一个主版本，避免同一 Session 在不同接口上表现成不同浏览器。
    """
    configured_ua = os.getenv("XIANYU_USER_AGENT", "").strip()
    configured_major = os.getenv("XIANYU_CHROME_MAJOR", "").strip()

    ua_match = re.search(r"Chrome/(\d+)", configured_ua)
    if ua_match:
        major = ua_match.group(1)
    elif configured_major.isdigit():
        major = configured_major
    else:
        major = "133"
        if sys.platform == "win32":
            try:
                import winreg

                for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
                    try:
                        with winreg.OpenKey(hive, r"Software\Google\Chrome\BLBeacon") as key:
                            version = str(winreg.QueryValueEx(key, "version")[0])
                            detected = version.split(".", 1)[0]
                            if detected.isdigit():
                                major = detected
                                break
                    except OSError:
                        continue
            except (ImportError, OSError):
                pass

    user_agent = configured_ua or (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        f"Chrome/{major}.0.0.0 Safari/537.36"
    )
    sec_ch_ua = os.getenv("XIANYU_SEC_CH_UA", "").strip() or (
        f'"Chromium";v="{major}", "Not_A Brand";v="24", '
        f'"Google Chrome";v="{major}"'
    )
    return user_agent, sec_ch_ua, major


class XianyuApis:
    def __init__(self, notifier=None):
        # notifier 为 None 时退化成空实现，方便单独使用本类或跑测试
        self.notifier = notifier
        self.url = 'https://h5api.m.goofish.com/h5/mtop.taobao.idlemessage.pc.login.token/1.0/'
        self.browser_user_agent, self.browser_sec_ch_ua, self.chrome_major = resolve_browser_identity()
        self.websocket_user_agent = (
            f"{self.browser_user_agent} DingTalk(2.1.5) OS(Windows/10) "
            f"Browser(Chrome/{self.chrome_major}.0.0.0) DingWeb/2.1.5 IMPaaS DingWeb/2.1.5"
        )
        self._risk_cookie_replacements = 0
        self.session = requests.Session()
        self.session.headers.update({
            'accept': 'application/json',
            'accept-language': 'zh-CN,zh;q=0.9',
            'cache-control': 'no-cache',
            'origin': 'https://www.goofish.com',
            'pragma': 'no-cache',
            'priority': 'u=1, i',
            'referer': 'https://www.goofish.com/',
            'sec-ch-ua': self.browser_sec_ch_ua,
            'sec-ch-ua-mobile': '?0',
            'sec-ch-ua-platform': '"Windows"',
            'sec-fetch-dest': 'empty',
            'sec-fetch-mode': 'cors',
            'sec-fetch-site': 'same-site',
            'user-agent': self.browser_user_agent,
        })
        logger.debug(f"浏览器请求身份已统一为 Chrome/{self.chrome_major}")
        
    def _alert(self, title, fields=None, level="error"):
        """发告警，notifier 未注入时静默跳过

        这些调用点都紧邻 sys.exit()，必须同步发送——异步任务来不及执行就进程没了。
        get_token 是普通同步方法，这里直接阻塞发送不违反 asyncio 约束。
        """
        if self.notifier:
            self.notifier.send(title=title, fields=fields or {}, level=level)

    def clear_duplicate_cookies(self):
        """清理重复的cookies"""
        # 创建一个新的CookieJar
        new_jar = requests.cookies.RequestsCookieJar()
        
        # 记录已经添加过的cookie名称
        added_cookies = set()
        
        # 按照cookies列表的逆序遍历（最新的通常在后面）
        cookie_list = list(self.session.cookies)
        cookie_list.reverse()
        
        for cookie in cookie_list:
            # 如果这个cookie名称还没有添加过，就添加到新jar中
            if cookie.name not in added_cookies:
                new_jar.set_cookie(cookie)
                added_cookies.add(cookie.name)
                
        # 替换session的cookies
        self.session.cookies = new_jar
        
        # 更新完cookies后，更新.env文件
        self.update_env_cookies()
        
    def update_env_cookies(self):
        """更新.env文件中的COOKIES_STR

        .env 同时存着 API_KEY 和 Cookie，写坏了机器人就起不来，所以：
        写前留一份 .env.bak，先写临时文件再原子替换。
        """
        try:
            # 获取当前cookies的字符串形式
            cookie_str = '; '.join([f"{cookie.name}={cookie.value}" for cookie in self.session.cookies])

            # 读取.env文件
            env_path = resolve_env_path()
            if not os.path.exists(env_path):
                logger.warning(".env文件不存在，无法更新COOKIES_STR")
                return

            with open(env_path, 'r', encoding='utf-8') as f:
                env_content = f.read()

            if 'COOKIES_STR=' not in env_content:
                logger.warning(".env文件中未找到COOKIES_STR配置项")
                return

            # 只替换该行；用函数式替换避免 cookie 里的 \1 \g 等被当成反向引用
            new_env_content = re.sub(
                r'^COOKIES_STR=.*$',
                lambda _: f'COOKIES_STR={cookie_str}',
                env_content,
                count=1,
                flags=re.MULTILINE,
            )

            # 写坏 .env 会导致下次启动失败，先备份
            shutil.copy2(env_path, env_path + '.bak')

            # 临时文件 + 替换，避免写到一半进程被杀留下半个文件
            tmp_path = env_path + '.tmp'
            with open(tmp_path, 'w', encoding='utf-8') as f:
                f.write(new_env_content)
            os.replace(tmp_path, env_path)

            logger.debug("已更新.env文件中的COOKIES_STR")
        except Exception as e:
            logger.warning(f"更新.env文件失败: {str(e)}")
        
    def hasLogin(self, retry_count=0):
        """调用hasLogin.do接口进行登录状态检查"""
        if retry_count >= 2:
            logger.error("Login检查失败，重试次数过多")
            return False
            
        try:
            url = 'https://passport.goofish.com/newlogin/hasLogin.do'
            params = {
                'appName': 'xianyu',
                'fromSite': '77'
            }
            data = {
                'hid': self.session.cookies.get('unb', ''),
                'ltl': 'true',
                'appName': 'xianyu',
                'appEntrance': 'web',
                '_csrf_token': self.session.cookies.get('XSRF-TOKEN', ''),
                'umidToken': '',
                'hsiz': self.session.cookies.get('cookie2', ''),
                'bizParams': 'taobaoBizLoginFrom=web',
                'mainPage': 'false',
                'isMobile': 'false',
                'lang': 'zh_CN',
                'returnUrl': '',
                'fromSite': '77',
                'isIframe': 'true',
                'documentReferer': 'https://www.goofish.com/',
                'defaultView': 'hasLogin',
                'umidTag': 'SERVER',
                'deviceId': self.session.cookies.get('cna', '')
            }
            
            response = self.session.post(url, params=params, data=data)
            res_json = response.json()
            
            if res_json.get('content', {}).get('success'):
                logger.debug("Login成功")
                # 清理和更新cookies
                self.clear_duplicate_cookies()
                return True
            else:
                logger.warning(f"Login失败: {res_json}")
                time.sleep(0.5)
                return self.hasLogin(retry_count + 1)
                
        except Exception as e:
            logger.error(f"Login请求异常: {str(e)}")
            time.sleep(0.5)
            return self.hasLogin(retry_count + 1)

    def get_token(self, device_id, retry_count=0):
        if retry_count >= 2:  # 最多重试3次
            logger.warning("获取token失败，尝试重新登陆")
            # 尝试通过hasLogin重新登录
            if self.hasLogin():
                logger.info("重新登录成功，重新尝试获取token")
                return self.get_token(device_id, 0)  # 重置重试次数
            else:
                logger.error("重新登录失败，Cookie已失效")
                logger.error("🔴 程序即将退出，请更新.env文件中的COOKIES_STR后重新启动")
                self._alert(
                    "🔴 Cookie 已失效，机器人已停止",
                    {"原因": "重新登录失败", "处理": "更新 .env 中的 COOKIES_STR 后重启程序"},
                )
                sys.exit(1)  # 直接退出程序

        params = {
            'jsv': '2.7.2',
            'appKey': '34839810',
            't': str(int(time.time() * 1000)),
            'sign': '',
            'v': '1.0',
            'type': 'originaljson',
            'accountSite': 'xianyu',
            'dataType': 'json',
            'timeout': '20000',
            'api': 'mtop.taobao.idlemessage.pc.login.token',
            'sessionOption': 'AutoLoginOnly',
            'spm_cnt': 'a21ybx.im.0.0',
            "spm_pre": "a21ybx.item.want.1.14ad3da6ALVq3n",
            "log_id": "14ad3da6ALVq3n"
        }
        data_val = '{"appKey":"444e9908a51d1cb236a27862abc769c9","deviceId":"' + device_id + '"}'
        data = {
            'data': data_val,
        }
        headers = {
            "Host": "h5api.m.goofish.com",
            "sec-ch-ua-platform": "\"Windows\"",
            "user-agent": self.browser_user_agent,
            "accept": "application/json",
            "sec-ch-ua": self.browser_sec_ch_ua,
            "content-type": "application/x-www-form-urlencoded",
            "sec-ch-ua-mobile": "?0",
            "origin": "https://www.goofish.com",
            "sec-fetch-site": "same-site",
            "sec-fetch-mode": "cors",
            "sec-fetch-dest": "empty",
            "referer": "https://www.goofish.com/",
            "accept-language": "en,zh-CN;q=0.9,zh;q=0.8,zh-TW;q=0.7,ja;q=0.6",
            "priority": "u=1, i"
        }
        # 简单获取token，信任cookies已清理干净
        token = self.session.cookies.get('_m_h5_tk', '').split('_')[0]
        
        sign = generate_sign(params['t'], token, data_val)
        params['sign'] = sign
        
        try:
            response = self.session.post('https://h5api.m.goofish.com/h5/mtop.taobao.idlemessage.pc.login.token/1.0/', headers=headers, params=params, data=data)
            res_json = response.json()
            
            if isinstance(res_json, dict):
                ret_value = res_json.get('ret', [])
                # 检查ret是否包含成功信息
                if not any('SUCCESS::调用成功' in ret for ret in ret_value):
                    # 检测风控/限流错误
                    error_msg = str(ret_value)
                    if 'RGV587' in error_msg or '被挤爆啦' in error_msg:
                        logger.error(f"❌ 触发风控: {ret_value}")
                        logger.error("🔴 这是服务端账号/会话校验，程序不会连续请求；请先在闲鱼网页版完成验证")

                        if self._risk_cookie_replacements >= 1:
                            logger.error("🔴 新 Cookie 仍被风控，已停止重试；请等待限制解除后再启动")
                            self._alert(
                                "🔴 新 Cookie 仍被风控，机器人已停止",
                                {
                                    "错误": str(ret_value)[:100],
                                    "处理": "停止重复请求，网页消息恢复正常后再启动机器人",
                                },
                            )
                            sys.exit(1)

                        # 告警必须发在 input() 之前：后台运行时进程会卡在这里等输入，
                        # 若等到 sys.exit 才通知，人根本不知道机器人已经停摆
                        self._alert(
                            "🔴 触发风控，机器人已暂停",
                            {
                                "错误": str(ret_value)[:100],
                                "处理": "进入闲鱼网页版 → 消息 → 过滑块 → 复制新 Cookie 更新 .env",
                            },
                        )

                        # 后台部署（systemd / nohup）时 stdin 不是终端，
                        # 直接 input() 会让进程永久挂住——既没退出也没工作，人还以为它在跑。
                        if not sys.stdin or not sys.stdin.isatty():
                            logger.error("🔴 非交互环境，无法等待人工输入 Cookie，进程退出")
                            self._alert(
                                "🔴 机器人已退出：触发风控且无法交互",
                                {
                                    "环境": "后台运行（stdin 非终端）",
                                    "处理": "过滑块后更新 .env 的 COOKIES_STR，再重启服务",
                                },
                            )
                            sys.exit(1)

                        # 获取用户输入的新Cookie
                        print("\n" + "="*50)
                        new_cookie_str = input("请输入新的Cookie字符串 (复制浏览器中的完整cookie，直接回车则退出程序): ").strip()
                        print("="*50 + "\n")

                        if new_cookie_str:
                            try:
                                # 解析cookie字符串并更新session
                                from http.cookies import SimpleCookie
                                cookie = SimpleCookie()
                                cookie.load(new_cookie_str)

                                required = {"unb", "cookie2", "_m_h5_tk", "_m_h5_tk_enc"}
                                missing = sorted(required.difference(cookie.keys()))
                                if missing:
                                    raise ValueError("Cookie 缺少必要字段: " + ", ".join(missing))

                                # 清空旧cookie并设置新cookie
                                self.session.cookies.clear()
                                for key, morsel in cookie.items():
                                    self.session.cookies.set(key, morsel.value, domain='.goofish.com')

                                logger.success("✅ Cookie已更新，正在尝试重连...")
                                # 同步更新到.env文件
                                self.update_env_cookies()

                                # 只允许新 Cookie 重试一次，避免风控期间递归刷接口
                                self._risk_cookie_replacements += 1
                                return self.get_token(device_id, 0)
                            except Exception as e:
                                logger.error(f"Cookie解析失败: {e}")
                                self._alert("🔴 Cookie 解析失败，程序退出", {"错误": str(e)[:100]})
                                sys.exit(1)
                        else:
                            logger.info("用户取消输入，程序退出")
                            self._alert("🔴 机器人已退出", {"原因": "用户取消输入 Cookie"})
                            sys.exit(1)

                    logger.warning(f"Token API调用失败，错误信息: {ret_value}")
                    # 处理响应中的Set-Cookie
                    if 'Set-Cookie' in response.headers:
                        logger.debug("检测到Set-Cookie，更新cookie")  # 降级为DEBUG并简化
                        self.clear_duplicate_cookies()
                    time.sleep(0.5)
                    return self.get_token(device_id, retry_count + 1)
                else:
                    logger.info("Token获取成功")
                    return res_json
            else:
                logger.error(f"Token API返回格式异常: {redact(res_json)}")
                return self.get_token(device_id, retry_count + 1)
                
        except Exception as e:
            logger.error(f"Token API请求异常: {str(e)}")
            time.sleep(0.5)
            return self.get_token(device_id, retry_count + 1)

    def get_item_info(self, item_id, retry_count=0):
        """获取商品信息，自动处理token失效的情况"""
        if retry_count >= 3:  # 最多重试3次
            logger.error("获取商品信息失败，重试次数过多")
            return {"error": "获取商品信息失败，重试次数过多"}
            
        params = {
            'jsv': '2.7.2',
            'appKey': '34839810',
            't': str(int(time.time() * 1000)),
            'sign': '',
            'v': '1.0',
            'type': 'originaljson',
            'accountSite': 'xianyu',
            'dataType': 'json',
            'timeout': '20000',
            'api': 'mtop.taobao.idle.pc.detail',
            'sessionOption': 'AutoLoginOnly',
            'spm_cnt': 'a21ybx.im.0.0',
        }
        
        data_val = '{"itemId":"' + item_id + '"}'
        data = {
            'data': data_val,
        }
        
        # 简单获取token，信任cookies已清理干净
        token = self.session.cookies.get('_m_h5_tk', '').split('_')[0]
        
        sign = generate_sign(params['t'], token, data_val)
        params['sign'] = sign
        
        try:
            response = self.session.post(
                'https://h5api.m.goofish.com/h5/mtop.taobao.idle.pc.detail/1.0/', 
                params=params, 
                data=data
            )
            
            res_json = response.json()
            # 检查返回状态
            if isinstance(res_json, dict):
                ret_value = res_json.get('ret', [])
                # 检查ret是否包含成功信息
                if not any('SUCCESS::调用成功' in ret for ret in ret_value):
                    error_msg = str(ret_value)
                    if 'RGV587' in error_msg or '被挤爆啦' in error_msg:
                        logger.warning(f"商品信息API触发风控，停止重试: {ret_value}")
                        return {"error": error_msg, "risk_control": True}
                    logger.warning(f"商品信息API调用失败，错误信息: {ret_value}")
                    # 处理响应中的Set-Cookie
                    if 'Set-Cookie' in response.headers:
                        logger.debug("检测到Set-Cookie，更新cookie")
                        self.clear_duplicate_cookies()
                    time.sleep(0.5)
                    return self.get_item_info(item_id, retry_count + 1)
                else:
                    logger.debug(f"商品信息获取成功: {item_id}")
                    return res_json
            else:
                logger.error(f"商品信息API返回格式异常: {res_json}")
                return self.get_item_info(item_id, retry_count + 1)
                
        except Exception as e:
            logger.error(f"商品信息API请求异常: {str(e)}")
            time.sleep(0.5)
            return self.get_item_info(item_id, retry_count + 1)
