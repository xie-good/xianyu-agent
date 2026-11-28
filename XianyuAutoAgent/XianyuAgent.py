import re
from typing import List, Dict
import os
from openai import OpenAI
from loguru import logger


class XianyuReplyBot:
    def __init__(self):
        # 初始化OpenAI客户端
        self.client = OpenAI(
            api_key=os.getenv("API_KEY"),
            base_url=os.getenv("MODEL_BASE_URL", "https://dashscope.aliyuncs.com/compatible-mode/v1"),
        )
        self._init_system_prompts()
        self._init_agents()
        self.router = IntentRouter(self.agents['classify'])
        self.last_intent = None  # 记录最后一次意图


    def _init_agents(self):
        """初始化各领域Agent"""
        self.agents = {
            'classify':ClassifyAgent(self.client, self.classify_prompt, self._safe_filter),
            'price': PriceAgent(self.client, self.price_prompt, self._safe_filter),
            'tech': TechAgent(self.client, self.tech_prompt, self._safe_filter),
            'default': DefaultAgent(self.client, self.default_prompt, self._safe_filter),

        }

    def _init_system_prompts(self):
        """加载各 Agent 的提示词。文件在 prompts/ 下，改完重启生效"""
        prompt_dir = "prompts"

        def load_prompt_content(name: str) -> str:
            path = os.path.join(prompt_dir, f"{name}.txt")
            if not os.path.exists(path):
                raise FileNotFoundError(
                    f"提示词文件不存在: {path}\n"
                    f"（请从 XianyuAutoAgent 目录启动，并确认 prompts/ 文件完整）"
                )

            with open(path, "r", encoding="utf-8") as f:
                content = f.read()
            logger.debug(f"已加载 {name}，{len(content)} 字符")
            return content

        try:
            # 加载分类提示词
            self.classify_prompt = load_prompt_content("classify_prompt")
            # 加载价格提示词
            self.price_prompt = load_prompt_content("price_prompt")
            # 加载技术提示词
            self.tech_prompt = load_prompt_content("tech_prompt")
            # 加载默认提示词
            self.default_prompt = load_prompt_content("default_prompt")
                
            logger.info("成功加载所有提示词")
        except Exception as e:
            logger.error(f"加载提示词时出错: {e}")
            raise

    def _safe_filter(self, text: str) -> str:
        """安全过滤模块"""
        blocked_phrases = ["微信", "QQ", "支付宝", "银行卡", "线下"]
        return "[安全提醒]请通过平台沟通" if any(p in text for p in blocked_phrases) else text

    def format_history(self, context: List[Dict]) -> str:
        """格式化对话历史，返回完整的对话记录"""
        # 过滤掉系统消息，只保留用户和助手的对话
        user_assistant_msgs = [msg for msg in context if msg['role'] in ['user', 'assistant']]
        return "\n".join([f"{msg['role']}: {msg['content']}" for msg in user_assistant_msgs])

    def detect_intent(self, user_msg: str, item_desc: str, context: List[Dict]) -> str:
        return self.router.detect(user_msg, item_desc, self.format_history(context))

    def generate_reply(self, user_msg: str, item_desc: str, context: List[Dict], *, detected_intent=None) -> str:
        """生成回复主流程"""
        # 记录用户消息
        # logger.debug(f'用户所发消息: {user_msg}')
        
        formatted_context = self.format_history(context)
        # logger.debug(f'对话历史: {formatted_context}')
        
        # 调用方可能已为实时查价完成路由，避免重复分类。
        if detected_intent is None:
            detected_intent = self.router.detect(user_msg, item_desc, formatted_context)



        # 2. 获取对应Agent

        internal_intents = {'classify'}  # 定义不对外开放的Agent

        if detected_intent == 'no_reply':
            # 无需回复的情况
            logger.info(f'意图识别完成: no_reply - 无需回复')
            self.last_intent = 'no_reply'
            return "-"  # 返回特殊标记，表示无需回复
        elif detected_intent in self.agents and detected_intent not in internal_intents:
            agent = self.agents[detected_intent]
            logger.info(f'意图识别完成: {detected_intent}')
            self.last_intent = detected_intent  # 保存当前意图
        else:
            agent = self.agents['default']
            logger.info(f'意图识别完成: default')
            self.last_intent = 'default'  # 保存当前意图
        
        # 3. 获取议价次数
        bargain_count = self._extract_bargain_count(context)
        logger.info(f'议价次数: {bargain_count}')

        # 4. 生成回复
        return agent.generate(
            user_msg=user_msg,
            item_desc=item_desc,
            context=formatted_context,
            bargain_count=bargain_count
        )
    
    def _extract_bargain_count(self, context: List[Dict]) -> int:
        """
        从上下文中提取议价次数信息
        
        Args:
            context: 对话历史
            
        Returns:
            int: 议价次数，如果没有找到则返回0
        """
        # 查找系统消息中的议价次数信息
        for msg in context:
            if msg['role'] == 'system' and '议价次数' in msg['content']:
                try:
                    # 提取议价次数
                    match = re.search(r'议价次数[:：]\s*(\d+)', msg['content'])
                    if match:
                        return int(match.group(1))
                except Exception:
                    pass
        return 0

    def reload_prompts(self):
        """重新加载所有提示词"""
        logger.info("正在重新加载提示词...")
        self._init_system_prompts()
        self._init_agents()
        logger.info("提示词重新加载完成")


class IntentRouter:
    """意图路由决策器"""

    def __init__(self, classify_agent):
        self.classify_agent = classify_agent

    def detect(self, user_msg: str, item_desc, context) -> str:
        """大模型优先的意图识别

        关键词短路对口语化问法（"这咋买""多少米""能用不"）覆盖不足，且技术优先
        会把"这个型号能便宜点吗"误判成 tech。现全部交大模型判断，只保留一条
        明确出价短路：直接报价或询问某个价格卖不卖。
        """
        #去掉标点符号
        text_clean = re.sub(r'[^\w\u4e00-\u9fa5]', '', user_msg)
        logger.debug(f"[\u8def\u7531] \u539f\u6587: {user_msg!r} -> \u6e05\u6d17: {text_clean!r}")
        
        # 明确出价直接进入议价，避免被误判为普通咨询。
        if (re.fullmatch(r'\d{1,6}(块|元|米|包邮)?', text_clean)
                or re.fullmatch(r'[¥￥]?\d+(?:\.\d{1,2})?(?:元|块钱?)?(?:卖不卖|能卖吗|卖吗)[？?]?', user_msg.strip())):
            logger.debug(f"[路由] 明确出价 {text_clean!r} -> price")
            return 'price'

        result = self.classify_agent.generate(
            user_msg=user_msg,
            item_desc=item_desc,
            context=context
        )
        logger.info(f"[路由] 大模型判定 {user_msg[:30]!r} -> {result}")
        return result


class BaseAgent:
    """Agent基类"""

    def __init__(self, client, system_prompt, safety_filter):
        self.client = client
        self.system_prompt = system_prompt
        self.safety_filter = safety_filter

    def generate(self, user_msg: str, item_desc: str, context: str, bargain_count: int = 0) -> str:
        """生成回复模板方法"""
        messages = self._build_messages(user_msg, item_desc, context)
        response = self._call_llm(messages)
        return self.safety_filter(response)

    def _build_messages(self, user_msg: str, item_desc: str, context: str) -> List[Dict]:
        """构建消息链"""
        return [
            {"role": "system", "content": f"【商品信息】{item_desc}\n【你与客户对话历史】{context}\n{self.system_prompt}"},
            {"role": "user", "content": user_msg}
        ]

    def _call_llm(self, messages: List[Dict], temperature: float = 0.75) -> str:
        """调用大模型"""
        response = self.client.chat.completions.create(
            model=os.getenv("MODEL_NAME", "qwen-max"),
            messages=messages,
            temperature=temperature,
            max_tokens=500,
            top_p=0.8
        )
        return response.choices[0].message.content


class PriceAgent(BaseAgent):
    """议价处理Agent"""

    def generate(self, user_msg: str, item_desc: str, context: str, bargain_count: int=0) -> str:
        """重写生成逻辑"""
        dynamic_temp = self._calc_temperature(bargain_count)
        messages = self._build_messages(user_msg, item_desc, context)
        messages[0]['content'] += f"\n▲当前议价轮次：{bargain_count}"

        response = self.client.chat.completions.create(
            model=os.getenv("MODEL_NAME", "deepseek-chat"),
            messages=messages,
            temperature=dynamic_temp,
            max_tokens=500,
            top_p=0.8
        )
        return self.safety_filter(response.choices[0].message.content)

    def _calc_temperature(self, bargain_count: int) -> float:
        """动态温度策略：越往后越松口，措辞也越灵活

        起点不能太低，0.3 会让第一轮议价反复吐同一句套话。
        """
        return min(0.7 + bargain_count * 0.05, 0.9)


class TechAgent(BaseAgent):
    """技术咨询Agent"""
    def generate(self, user_msg: str, item_desc: str, context: str, bargain_count: int=0) -> str:
        """重写生成逻辑"""
        messages = self._build_messages(user_msg, item_desc, context)
        # messages[0]['content'] += "\n▲知识库：\n" + self._fetch_tech_specs()

        response = self.client.chat.completions.create(
            model=os.getenv("MODEL_NAME", "deepseek-chat"),
            messages=messages,
            temperature=0.75,
            max_tokens=500,
            top_p=0.8,
            extra_body={
                "enable_search": True,
            }
        )

        return self.safety_filter(response.choices[0].message.content)


    # def _fetch_tech_specs(self) -> str:
    #     """模拟获取技术参数（可连接数据库）"""
    #     return "功率：200W@8Ω\n接口：XLR+RCA\n频响：20Hz-20kHz"


class ClassifyAgent(BaseAgent):
    """意图识别Agent"""

    VALID_INTENTS = ('price', 'tech', 'default', 'no_reply')

    def _call_llm(self, messages: List[Dict], *args) -> str:
        """分类要的是稳定，不是多样性，温度钉死在低位"""
        return super()._call_llm(messages, temperature=0.1)

    def generate(self, **args) -> str:
        """返回归一化后的意图标签

        全走大模型分类后，这里是唯一的意图来源，必须能容忍模型的输出抖动：
        多余空白、标点、大小写、以及"这属于price类"这种夹带解释的回答。
        """
        raw = super().generate(**args) or ''
        text = raw.strip().strip('。.、"\'` \n').lower()

        # 正常情况：模型只吐一个标签
        if text in self.VALID_INTENTS:
            return text

        # 模型夹带了解释，从中捞出唯一命中的标签
        hits = [i for i in self.VALID_INTENTS if i in text]
        if len(hits) == 1:
            logger.debug(f"意图输出含冗余内容，已提取: {raw!r} -> {hits[0]}")
            return hits[0]

        logger.warning(f"无法解析意图输出 {raw!r}，回退 default")
        return 'default'


class DefaultAgent(BaseAgent):
    """默认处理Agent"""

    def _call_llm(self, messages: List[Dict], *args) -> str:
        """限制默认回复长度"""
        response = super()._call_llm(messages, temperature=0.7)
        return response
