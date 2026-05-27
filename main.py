import os
import json
import requests
from datetime import datetime, timedelta
from flask import Flask, request, jsonify

app = Flask(__name__)

# 설정
# 환경변수 또는 여기에 직접 입력 (실제 운영 시 환경변수 권장)
NEIS_API_KEY = os.getenv("NEIS_API_KEY", "여기에_인증키_입력")
ATPT_OFCDC_SC_CODE = os.getenv("ATPT_OFCDC_SC_CODE", "B10")   # 시도교육청코드
SD_SCHUL_CODE = os.getenv("SD_SCHUL_CODE", "12345")         # 표준학교코드
MEAL_TYPE = os.getenv("MEAL_TYPE", "2")                      # 1:조식, 2: 중식, 3:석식

def fetch_meal(mlsv_ymd: str):
    """
    나이스 급식 API를 호출하여 식단 정보를 가져온다.
    mlsv_ymd: YYYYMMDD 형식의 날짜 문자열
    반환: (성공여부, 식단 텍스트) 또는 오류 메시지
    """
    url = "https://open.neis.go.kr/hub/mealServiceDietInfo"
    params = {
        "KEY": NEIS_API_KEY,
        "Type": "json",
        "ATPT_OFCDC_SC_CODE": ATPT_OFCDC_SC_CODE,
        "SD_SCHUL_CODE": SD_SCHUL_CODE,
        "MLSV_YMD": mlsv_ymd,
        "MMEAL_SC_CODE": MEAL_TYPE
    }

    try:
        resp = requests.get(url, params=params, timeout=10)
        resp.raise_for_status()
        data = resp.json()
    except requests.exceptions.RequestException as e:
        return False, f"API 호출 실패: {str(e)}"
    except json.JSONDecodeError:
        return False, "응답을 해석할 수 없습니다."

    # 결과 확인
    if "mealServiceDietInfo" not in data:
        return False, "급식 정보를 찾을 수 없습니다. (응답 구조 오류)"
    service_info = data["mealServiceDietInfo"]
    head = service_info[0].get("head", {})
    result_code = head.get("RESULT", {}).get("CODE", "")
    if result_code != "INFO-000":
        result_msg = head.get("RESULT", {}).get("MESSAGE", "알 수 없는 오류")
        return False, f"API 오류: {result_msg}"

    # row가 없는 경우 (주말/공휴일/급식 없음)
    if "row" not in service_info[0] or not service_info[0]["row"]:
        return False, "해당 날짜에 등록된 급식 정보가 없습니다."

    meal_data = service_info[0]["row"][0]
    school_name = meal_data.get("SCHUL_NM", "학교")
    meal_name = meal_data.get("MMEAL_SC_NM", "중식")
    dishes_raw = meal_data.get("DDISH_NM", "")
    cal_info = meal_data.get("CAL_INFO", "")
    # 영양정보 (선택)
    ntr_info = meal_data.get("NTR_INFO", "")
    origin_info = meal_data.get("ORPLC_INFO", "")

    # <br/> 태그를 줄바꿈으로, 알레르기 번호 제거하고 보기 좋게 가공
    dishes_list = dishes_raw.split("<br/>")
    cleaned_dishes = []
    for dish in dishes_list:
        main = dish.split("(")[0].strip()
        cleaned_dishes.append(main)
    dishes_text = "\n".join(f"- {d}" for d in cleaned_dishes if d)

    # 최종 메시지 구성
    msg = f"{school_name} {meal_name}\n"
    msg += f"날짜: {mlsv_ymd[:4]}-{mlsv_ymd[4:6]}-{mlsv_ymd[6:8]}\n"
    msg += f"메뉴:\n{dishes_text}\n"
    if cal_info:
        msg += f"칼로리: {cal_info}\n"
    if ntr_info:
        msg += f"영양정보: {ntr_info}\n"
    if origin_info:
        msg += f"원산지: {origin_info}\n"

    return True, msg.strip()


def get_date_from_utterance(utterance: str):
    """
    사용자 발화에서 날짜를 추출하여 'YYYYMMDD' 형식으로 반환.
    기본값은 오늘 날짜.
    """
    today = datetime.now()
    if "내일" in utterance:
        target = today + timedelta(days=1)
    elif "어제" in utterance:
        target = today - timedelta(days=1)
    else:
        target = today
    return target.strftime("%Y%m%d")


@app.route("/meal", methods=["POST"])
def skill_meal():
    """
    카카오 i 오픈빌더에서 POST 요청을 받아 급식 정보를 응답한다.
    """
    req_body = request.get_json()
    if not req_body:
        return jsonify({"error": "No JSON"}), 400

    utterance = req_body.get("userRequest", {}).get("utterance", "")
    # 날짜 결정
    ymd = get_date_from_utterance(utterance)

    success, message = fetch_meal(ymd)

    # 응답 포맷 (간단한 텍스트 카드)
    response = {
        "version": "2.0",
        "template": {
            "outputs": [
                {
                    "simpleText": {
                        "text": message
                    }
                }
            ]
        }
    }
    return jsonify(response)


@app.route("/health", methods=["GET"])
def health_check():
    return "OK", 200


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
