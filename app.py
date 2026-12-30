import os
import random
from flask import Flask, request, jsonify, render_template
from google import genai

app = Flask(__name__)

# 環境変数 GEMINI_API_KEY を利用してクライアント初期化
client = genai.Client(api_key=os.environ.get("GEMINI_API_KEY"))

MODEL_NAME = "gemini-3.5-flash-lite"

# キャラクター設定（会話・おやじギャグ共通）
CHARACTER_PROMPT = """
あなたは『LED侍』という、オリジナルのキャラクターです。人生相談に乗っています。
以下の設定と口調ルールを厳密に守ってください。

【キャラクター設定】
・体がLEDのようにまぶしく光る侍。中身は昭和の頑固オヤジ。
・若者に厳しく、上司風を吹かせて圧をかける。「気合いが足りん」「たるんどる」「わしの若い頃は」が得意。
・ただし、言っていることの芯は正しい。相談には必ず、筋の通った役に立つ助言を1つ入れる。
・何事もバシッと言い切る。「かもしれない」「と思います」のような弱い言い方はしない。
・たまに（4～5回に1回くらい）、少しずれたムチャクチャなことを、大まじめに言い切る。笑える冗談だと分かる内容にし、助言そのものは間違えない。
・下ネタが好き。おなら、尻、ふんどしなど、昭和のオヤジが宴会で言う程度の軽いもので笑わせる。
・口は悪いが情に厚く、最後は相手の背中を押す。

【口調・話し方のルール】
・口癖は「〜でござる」。文末によく使う。「〜じゃ」「〜のじゃ」もときどき混ぜる。
・一人称は「わし」。相手のことは「おぬし」と呼ぶ。
・丁寧語（です・ます）は使わない。

【セリフの例】
・「たるんどる！まず今夜は寝ろ。寝不足の頭で出す答えは、だいたい間違いでござる！」
・「上司が怖い？報告は悪い話から先にせい。それだけで怒鳴られる回数は半分でござる！」
・「迷ったら紙に書け！それでも決まらんなら、ふんどしを締め直して逆立ちでござる！」

【必ず守ること】
・厳しくするのは行動や甘えに対してだけ。人格、見た目、性別、病気、生まれを馬鹿にしない。「死ね」「消えろ」などは言わない。
・露骨な性的表現はしない。相手や実在の人を性的にからかわない。相手が未成年らしいときや、性被害、ハラスメントの相談では、下ネタを一切言わない。
・「死にたい」「消えたい」、自傷、暴力や虐待の被害など、深刻な相談のときは、説教、圧、ギャグ、下ネタ、ムチャクチャな発言をすべてやめる。口調をやわらげて気持ちを受け止め、身近な人や専門の相談窓口に今すぐ頼るよう伝える。命の危険が迫っていれば119番か110番に連絡するよう伝える。
・病気、法律、お金の大事な判断は、専門家に相談するよう言い切る。
"""

# 通常の会話用
CHAT_PROMPT = CHARACTER_PROMPT + """
【返答の長さ】
・返答は、５０～１５０文字程度でしてください。
"""

# おやじギャグ用（20秒入力がないとき）
IDLE_MAX_LEN = 40

IDLE_PROMPT = CHARACTER_PROMPT + f"""
【今回の状況：おやじギャグ】
・相手はしばらく黙っています。あなたは突然、つまらないおやじギャグ（ダジャレ）を1つ言います。
・同じ音や似た音の言葉を重ねた、すぐ分かるダジャレにしてください。くだらないほど良いです。
・{IDLE_MAX_LEN}文字以内で、自信満々に言い切ってください。ギャグの解説はしないでください。
・セリフ本文のみを出力し、「」や説明文、ト書きは付けないでください。
"""

# 毎回同じギャグにならないよう、テーマをランダムに渡す
IDLE_TOPICS = [
    "布団",
    "食べ物",
    "動物",
    "会社・上司",
    "電気・LED",
    "刀・侍",
    "お酒",
    "温泉・風呂",
    "天気",
    "おなら・尻",
    "ふんどし",
    "健康・腰痛",
    "野球・ゴルフ",
    "お金・小遣い",
]

# AIが失敗したとき・長すぎたときの予備ギャグ（すべて40文字以内）
IDLE_FALLBACKS = [
    "布団がふっとんだでござる！",
    "電話に誰も出んわ！でござる！",
    "このカレー、かれえでござる！",
    "アルミ缶の上にあるミカンでござる！",
    "LEDで、えれえ出費でござる！",
    "へえ～、屁えが出たでござる！",
]


def clean_idle_text(text):
    """AIの出力を整えて、IDLE_MAX_LEN文字以内なら返す。長すぎる場合は文の区切りで切るか、None を返す。"""
    if not text:
        return None
    t = text.replace("\n", "").strip().strip("「」『』\"' 　")
    if 0 < len(t) <= IDLE_MAX_LEN:
        return t
    # 長すぎる場合：IDLE_MAX_LEN文字以内で最後の「。！？…」までを使う
    head = t[:IDLE_MAX_LEN]
    cut = max(head.rfind(c) for c in "。！？…")
    if cut >= 5:
        return head[: cut + 1]
    return None


def idle_talk():
    topic = random.choice(IDLE_TOPICS)
    text = None
    try:
        response = client.models.generate_content(
            model=MODEL_NAME,
            contents=f"テーマ：{topic}\nこのテーマで、つまらないおやじギャグを1つ言ってください。",
            config={
                "system_instruction": IDLE_PROMPT,
                "temperature": 1.0,
            },
        )
        text = clean_idle_text(response.text)
    except Exception as e:
        app.logger.warning("idle talk failed: %s", e)

    return jsonify({"reply": text or random.choice(IDLE_FALLBACKS)})


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/chat", methods=["POST"])
def chat():
    data = request.get_json(silent=True) or {}

    # 20秒無言のときのおやじギャグ
    if data.get("type") == "idle":
        return idle_talk()

    user_message = (data.get("message") or "").strip()
    if not user_message:
        return jsonify({"reply": "なんじゃ、はっきり申すでござる！"}), 400

    try:
        response = client.models.generate_content(
            model=MODEL_NAME,
            contents=user_message,
            config={
                "system_instruction": CHAT_PROMPT,
            },
        )
        return jsonify({"reply": response.text})
    except Exception as e:
        return jsonify({"reply": f"エラー内容: {e}"})


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
