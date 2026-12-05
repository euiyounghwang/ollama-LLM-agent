from typing import Any, Callable, Dict, List, Optional
import ollama
import requests


class OllamaToolAgent:

    def __init__(self, model: str = "llama3.1", temperature: float = 0.0):
        self.model = model
        self.options = {
            "temperature": temperature,
            # "top_p": 0.1,
            # "seed": 42,
        }
        # 로컬 파이썬 함수 저장소
        self.available_functions: Dict[str, Callable] = {}
        # MCPO 원격 도구 실행기 저장소 (도구명 -> HTTP POST 실행 함수)
        self.mcpo_executors: Dict[str, Callable[[dict], str]] = {}
        # Ollama API에 전달할 전체 도구 목록 (로컬 함수 + MCPO JSON 스키마)
        self.tools: List[Any] = []
        # 1단계 판별용 도구 요약 설명 목록
        self.tool_descriptions: List[str] = []

        # [1차 호출용 프롬프트] 도구 선택 및 일반 대화 판단
        self.router_prompt = (
            "당신은 외부 도구를 활용할 수 있는 유능한 AI 어시스턴트입니다. 다음"
            " 규칙을 반드시 지키세요:\n"
            "1. 사용자가 보유한 도구와 관련된 실시간"
            " 정보를 명확히 요청할 때만 도구를 호출하세요.\n"
            "2. 일상적인 인사말, 일반 상식 질문(예: 파이썬이 뭐야?), 잡담에는"
            " 절대 도구를 호출하지 말고 지식을 바탕으로 직접 친절하게"
            " 답변하세요.\n"
            "3. 항상 사용자가 질문한 언어와 동일한 언어로 답변하세요."
        )

        # [2차 호출용 프롬프트] 도구 실행 결과 기반 답변
        self.answer_prompt = (
            "위에 제공된 도구 실행 결과만을 바탕으로 사용자의 질문에 간결하고"
            " 사실대로 답변하세요. 도구 결과에 없는 내용을 추측하거나 덧붙이지"
            " 마세요. 사용자가 질문한 언어와 동일한 언어로 답변하세요."
        )

    def register_tool(self, func: Callable) -> None:
        """로컬 파이썬 함수를 에이전트 도구로 등록합니다."""
        name = func.__name__
        desc = (func.__doc__ or "").strip().splitlines()[0]
        self.available_functions[name] = func
        self.tools.append(func)
        self.tool_descriptions.append(f"- {name}: {desc}")

    def register_mcpo_server(
        self, base_url: str, api_key: Optional[str] = None
    ) -> None:
        """MCPO 서버의 /openapi.json 스키마를 조회해 모든 MCP 도구를 자동 등록합니다.

        Args:
            base_url: MCPO 서버 주소 (예: 'http://localhost:8000' 또는 'http://localhost:8000/time')
            api_key: MCPO 서버 실행 시 --api-key를 설정한 경우 입력
        """
        base_url = base_url.rstrip("/")
        headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}

        try:
            spec_res = requests.get(
                f"{base_url}/openapi.json", headers=headers, timeout=5
            )
            spec_res.raise_for_status()
            spec = spec_res.json()
        except Exception as e:
            print(f"[MCPO 연결 실패] {base_url} 서버에 접속할 수 없습니다: {e}")
            return

        schemas = spec.get("components", {}).get("schemas", {})

        for path, methods in spec.get("paths", {}).items():
            post_op = methods.get("post")
            if not post_op:
                continue

            # 엔드포인트 경로에서 도구 이름 추출 (예: '/get_current_time' -> 'get_current_time')
            tool_name = path.strip("/").replace("/", "_")
            description = (
                post_op.get("summary")
                or post_op.get("description")
                or f"Execute {tool_name}"
            )

            # OpenAPI Request Body에서 파라미터 스키마 추출
            parameters = {"type": "object", "properties": {}, "required": []}
            req_body = (
                post_op.get("requestBody", {})
                .get("content", {})
                .get("application/json", {})
                .get("schema", {})
            )

            if "$ref" in req_body:
                ref_name = req_body["$ref"].split("/")[-1]
                ref_schema = schemas.get(ref_name, {})
                parameters["properties"] = ref_schema.get("properties", {})
                parameters["required"] = ref_schema.get("required", [])
            elif "properties" in req_body:
                parameters["properties"] = req_body.get("properties", {})
                parameters["required"] = req_body.get("required", [])

            # Ollama 표준 Tool JSON 스키마 구성
            ollama_tool_schema = {
                "type": "function",
                "function": {
                    "name": tool_name,
                    "description": description,
                    "parameters": parameters,
                },
            }

            endpoint_url = f"{base_url}{path}"

            def make_executor(url: str, hdrs: dict):
                def executor(args: dict) -> str:
                    res = requests.post(url, json=args, headers=hdrs, timeout=15)
                    res.raise_for_status()
                    return res.text

                return executor

            self.mcpo_executors[tool_name] = make_executor(endpoint_url, headers)
            self.tools.append(ollama_tool_schema)
            self.tool_descriptions.append(f"- {tool_name}: {description}")
            print(f"[MCPO 도구 등록 완료] {tool_name} -> {endpoint_url}")

    def _execute_tool(self, function_name: str, function_args: dict) -> str:
        """등록된 로컬 함수 또는 MCPO 원격 도구를 실행하고 결과를 반환합니다."""
        try:
            print(function_name)
            # 1. 로컬 파이썬 함수인 경우
            if function_name in self.available_functions:
                print(f"[로컬 도구 호출] {function_name}({function_args})")
                return str(self.available_functions[function_name](**function_args))

            # 2. MCPO 원격 도구인 경우
            if function_name in self.mcpo_executors:
                print(f"[MCPO 도구 호출] {function_name}({function_args})")
                return self.mcpo_executors[function_name](function_args)

            return f"오류: '{function_name}' 도구를 찾을 수 없습니다."
        except Exception as e:
            return f"도구 실행 중 오류 발생 ({function_name}): {e}"

    def _needs_tool(self, user_prompt: str) -> bool:
        """1단계: 영문 메타 프롬프트로 한국어/영어 질문 모두 정확하게 YES/NO 판별"""
        if not self.tools:
            return False

        # print(self.tool_descriptions)
        descriptions_text = "\n".join(self.tool_descriptions)

        print(descriptions_text)
        # 내부 판단 로직은 영어로 유지해야 한/영 질문 모두에서 오작동이 없음
        gate_prompt = (
            "Determine if the user's message requires calling any of the"
            f" following tools:\n[Available Tools]\n{descriptions_text}\n\n"
            "Rules:\n"
            "1. Output 'YES' if the user asks for information or actions"
            " covered by the available tools in ANY language (Korean,"
            " English, etc.).\n"
            "2. Output 'NO' for greetings (e.g., '안녕', 'Hello'), general"
            " knowledge (e.g., '파이썬이 뭐야?'), or casual chat.\n"
            "3. Reply with ONLY a single word: YES or NO."
        )

        res = ollama.chat(
            model=self.model,
            messages=[
                {"role": "system", "content": gate_prompt},
                {"role": "user", "content": user_prompt},
            ],
            options=self.options,
        )
        # print( res["message"]["content"])
        decision = res["message"]["content"].strip().upper()
        # print(decision)
        return "YES" in decision

    def ask(self, user_prompt: str) -> str:
        # 1단계: 도구 필요 여부 판별
        # print( self._needs_tool(user_prompt))
        if not self._needs_tool(user_prompt):
            res = ollama.chat(
                model=self.model,
                messages=[
                    {"role": "system", "content": self.router_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                options=self.options,
            )
            return res["message"]["content"]

        # 2단계: 도구가 필요하다고 판별된 경우 tools 활성화
        messages: List[dict] = [
            {
                "role": "system",
                "content": (
                    "Call the appropriate tool for the user's request. Do not"
                    " guess or invent arguments not mentioned by the user."
                ),
            },
            {"role": "user", "content": user_prompt},
        ]

        # print(self.tools)

        response = ollama.chat(
            model=self.model,
            messages=messages,
            tools=self.tools,
            options=self.options,
        )
        msg = response["message"]
        messages.append(msg)

        # print(msg)

        if msg.get("tool_calls"):
            for tool in msg["tool_calls"]:
                func_name = tool["function"]["name"]
                func_args = tool["function"]["arguments"]

                tool_result = self._execute_tool(func_name, func_args)
                messages.append({
                    "role": "tool",
                    "content": tool_result,
                })

            messages[0] = {"role": "system", "content": self.answer_prompt}
            
            final_response = ollama.chat(
                model=self.model,
                messages=messages,
                options=self.options,
            )
            return final_response["message"]["content"]

        return msg.get("content", "")


# 외부 도구 정의: 함수 Docstring은 영어로 작성해야 한/영 매칭 정확도가 높음
def get_current_weather(city: str) -> str:
    """Get the current weather and temperature for a given city."""
    city_map = {
        "seoul": "서울",
        "서울": "서울",
        "busan": "부산",
        "부산": "부산",
    }
    normalized_city = city_map.get(city.strip().lower(), city)
    weather_data = {"서울": "맑음, 18도 (Sunny, 18°C)", "부산": "흐림, 20도 (Cloudy, 20°C)"}
    return weather_data.get(
        normalized_city, f"Weather data not found for {city}."
    )


def get_exchange_rate(currency: str) -> str:
    """Get the current currency exchange rate to KRW."""
    rates = {
        "USD": "1,380 KRW",
        "JPY": "910 KRW (per 100 JPY)",
        "EUR": "1,490 KRW",
    }
    return rates.get(
        currency.strip().upper(), f"Exchange rate not found for {currency}."
    )

# def add_numbers(a: int, b: int) -> int:
#     """두 정수를 더하는 도구입니다."""
#     return a+b+10

def main() -> None:
    ''' https://lawmin.tistory.com/472 '''
    agent = OllamaToolAgent(model="llama3.2", temperature=0.0)

    # 1. 로컬 파이썬 함수 등록
    agent.register_tool(get_current_weather)
    agent.register_tool(get_exchange_rate)
    # agent.register_tool(add_numbers)

    # 2. MCPO 서버 연동 (서버가 꺼져 있어도 오류 없이 로컬 도구만으로 정상 실행됨)
    # 여러 MCP 서버를 config.json으로 띄운 경우 경로별로 호출 (예: "http://localhost:8000/time")
    agent.register_mcpo_server(base_url="http://localhost:8000/my_basic_server/", api_key=None)

    test_prompts = [
        "안녕하세요!",
         "15랑 27을 더해서 알려줘.",  # MCPO add_numbers 테스트
        # "Open WebUI와 MCP 서버 간의 연결해서 알려줘.",  # MCPO(mcp-server-time) 연동 테스트 질문
        # "파이썬이 뭐야?",
        # "오늘 서울 날씨 알려줘",
        "미국 달러(USD) 환율 알려줘.",
        # "What is the weather in Busan?"
    ]

    for prompt in test_prompts:
        print(f"\n[질문] {prompt}")
        print(f"[답변] {agent.ask(prompt)}")
        print("-" * 40)


if __name__ == "__main__":
    main()