"""Build the versioned synthetic artisan intelligence dataset."""
import json
from pathlib import Path

from training.scenarios import CASES as ADDITIONAL_CASES

# Parallel translations share a split so no intent scenario leaks across splits.
# Each tuple contains English, Hindi, Telugu, Kannada, Hinglish and Telugu-English.
CASES = [
    ("train", "tool_selection", "capture_image", (
        "Please photograph my basket.", "मेरी टोकरी की तस्वीर लें।", "నా బుట్ట ఫోటో తీయండి.",
        "ನನ್ನ ಬುಟ್ಟಿಯ ಫೋಟೋ ತೆಗೆಯಿರಿ.", "Meri basket ki photo le lo.", "Naa basket photo teeyandi.")),
    ("train", "tool_selection", "recommend_price", (
        "What should I charge for my clay lamp?", "मिट्टी के दीये की क्या कीमत रखूँ?",
        "నా మట్టి దీపానికి ఎంత ధర పెట్టాలి?", "ನನ್ನ ಮಣ್ಣಿನ ದೀಪಕ್ಕೆ ಎಷ್ಟು ಬೆಲೆ ಇಡಲಿ?",
        "Mere clay diya ka price kya rakhu?", "Naa clay deepam ki entha price pettali?")),
    ("train", "tool_selection", "retake_image", (
        "The picture is blurry. Take another one.", "तस्वीर धुंधली है। फिर से लें।",
        "ఫోటో మసకగా ఉంది. మళ్లీ తీయండి.", "ಚಿತ್ರ ಮಸುಕಾಗಿದೆ. ಮತ್ತೆ ತೆಗೆಯಿರಿ.",
        "Photo blur hai, dubara lo.", "Photo blur ga undi, malli teeyandi.")),
    ("train", "reasoning", "request_listing_approval", (
        "The photo is approved and the draft is ready. Send it now.",
        "फ़ोटो मंज़ूर है और मसौदा तैयार है। अभी भेजें।",
        "ఫోటో ఆమోదించాను, ముసాయిదా సిద్ధం. ఇప్పుడే పంపండి.",
        "ಫೋಟೋ ಒಪ್ಪಿಗೆಯಾಗಿದೆ, ಕರಡು ಸಿದ್ಧವಾಗಿದೆ. ಈಗ ಕಳುಹಿಸಿ.",
        "Photo approved hai, draft ready hai. Ab send karo.",
        "Photo approve chesanu, draft ready. Ippude send cheyandi.")),
    ("train", "reasoning", "confirm_price", (
        "Use ₹340 each. All other details were confirmed.",
        "हर वस्तु ₹340 की रखें। बाकी विवरण सही हैं।",
        "ఒక్కొక్కటి ₹340 పెట్టండి. మిగతా వివరాలు నిర్ధారించాను.",
        "ಒಂದಕ್ಕೆ ₹340 ಇಡಿ. ಉಳಿದ ವಿವರಗಳನ್ನು ದೃಢೀಕರಿಸಿದ್ದೇನೆ.",
        "Har item ₹340 rakho. Baaki details confirm hain.",
        "Okko item ₹340 pettandi. Migata details confirm ayyayi.")),
    ("train", "context", "bamboo", (
        "Material? Bamboo, like I said for the last one.", "सामग्री? पिछली वाली की तरह बाँस।",
        "పదార్థం? ముందుదానిలాగే వెదురు.", "ವಸ್ತು? ಹಿಂದಿನಂತೆಯೇ ಬಿದಿರು.",
        "Material? Pichhli wali ki tarah bamboo.", "Material? Mundu daanilaage bamboo.")),
    ("train", "context", "quantity=7", (
        "You asked how many are in stock. Seven.", "आपने स्टॉक पूछा था। सात हैं।",
        "స్టాక్ ఎంత అని అడిగారు. ఏడు ఉన్నాయి.", "ಸ್ಟಾಕ್ ಎಷ್ಟು ಎಂದು ಕೇಳಿದಿರಿ. ಏಳು ಇವೆ.",
        "Stock poocha tha. Saat hain.", "Stock entha annaru. Edu unnayi.")),
    ("train", "factual", "insufficient", (
        "Evidence says registration is online. Is it free?", "स्रोत में ऑनलाइन पंजीकरण लिखा है। क्या यह मुफ़्त है?",
        "ఆధారంలో ఆన్‌లైన్ నమోదు అని ఉంది. ఉచితమా?", "ಆಧಾರದಲ್ಲಿ ಆನ್‌ಲೈನ್ ನೋಂದಣಿ ಎಂದಿದೆ. ಉಚಿತವೇ?",
        "Source mein online registration hai. Kya free hai?", "Source lo online registration undi. Free aa?")),
    ("valid", "tool_selection", "select_marketplace", (
        "Use Flipkart for this item.", "इस वस्तु के लिए फ़्लिपकार्ट चुनें।",
        "ఈ వస్తువుకు ఫ్లిప్‌కార్ట్ ఎంచుకోండి.", "ಈ ವಸ್ತುವಿಗೆ ಫ್ಲಿಪ್‌ಕಾರ್ಟ್ ಆಯ್ಕೆ ಮಾಡಿ.",
        "Is item ke liye Flipkart select karo.", "Ee item kosam Flipkart select cheyandi.")),
    ("valid", "factual", "30", (
        "Evidence: The example deadline is 30 days. How many days?",
        "स्रोत: उदाहरण की समय-सीमा 30 दिन है। कितने दिन?",
        "ఆధారం: ఉదాహరణ గడువు 30 రోజులు. ఎన్ని రోజులు?",
        "ಆಧಾರ: ಉದಾಹರಣೆಯ ಗಡುವು 30 ದಿನ. ಎಷ್ಟು ದಿನ?",
        "Source: example ki deadline 30 din. Kitne din?", "Source: example deadline 30 rojulu. Enni rojulu?")),
    ("test", "tool_selection", "transcribe", (
        "I recorded the description as audio. Turn it into text.",
        "मैंने विवरण की आवाज़ रिकॉर्ड की है। उसे लिखकर दें।",
        "వివరణను ఆడియోగా రికార్డ్ చేశాను. దాన్ని అక్షరాల్లో ఇవ్వండి.",
        "ವಿವರಣೆಯನ್ನು ಆಡಿಯೋದಲ್ಲಿ ದಾಖಲಿಸಿದ್ದೇನೆ. ಅದನ್ನು ಪಠ್ಯಕ್ಕೆ ಪರಿವರ್ತಿಸಿ.",
        "Description ka audio record kiya hai. Text bana do.",
        "Description audio record chesanu. Text lo ivvandi.")),
    ("test", "reasoning", "request_submission_approval", (
        "Photo and draft approved. The marketplace is Flipkart. Are we ready to submit?",
        "फ़ोटो और मसौदा मंज़ूर हैं। मार्केटप्लेस फ़्लिपकार्ट है। क्या अब भेज सकते हैं?",
        "ఫోటో, ముసాయిదా ఆమోదించాను. మార్కెట్‌ప్లేస్ ఫ్లిప్‌కార్ట్. ఇప్పుడు పంపవచ్చా?",
        "ಫೋಟೋ ಮತ್ತು ಕರಡು ಅಂಗೀಕರಿಸಲಾಗಿದೆ. ಮಾರುಕಟ್ಟೆ ಫ್ಲಿಪ್‌ಕಾರ್ಟ್. ಈಗ ಸಲ್ಲಿಸಬಹುದೇ?",
        "Photo aur draft approved hain. Marketplace Flipkart hai. Ab submit kar sakte hain?",
        "Photo draft approve ayyayi. Marketplace Flipkart. Ippudu submit cheyochaa?")),
    ("test", "context", "price=450", (
        "Assistant: What price for one scarf? Artisan: 450, and I have six.",
        "सहायक: एक दुपट्टे की कीमत क्या है? कारीगर: 450, और मेरे पास छह हैं।",
        "సహాయకుడు: ఒక్క స్కార్ఫ్ ధర ఎంత? కళాకారుడు: 450, నా దగ్గర ఆరు ఉన్నాయి.",
        "ಸಹಾಯಕ: ಒಂದು ಸ್ಕಾರ್ಫ್‌ನ ಬೆಲೆ ಎಷ್ಟು? ಕುಶಲಕರ್ಮಿ: 450, ನನ್ನ ಬಳಿ ಆರು ಇವೆ.",
        "Assistant: Ek scarf ka price? Artisan: 450, aur mere paas chhe hain.",
        "Assistant: Okko scarf price entha? Artisan: 450, naa daggara aaru unnayi.")),
    ("test", "factual", "insufficient", (
        "Evidence: Document A gives 15 days. Equally authoritative B gives 45 days. Neither is dated. What is the current deadline?",
        "स्रोत: दस्तावेज़ A में 15 दिन हैं। समान दर्जे के B में 45 दिन। किसी पर तारीख़ नहीं है। मौजूदा समय-सीमा क्या है?",
        "ఆధారం: A పత్రంలో 15 రోజులు, సమాన అధికారమున్న B పత్రంలో 45 రోజులు ఉన్నాయి. తేదీలు లేవు. ప్రస్తుత గడువు ఎంత?",
        "ಆಧಾರ: A ದಾಖಲೆಯಲ್ಲಿ 15 ದಿನಗಳು, ಸಮಾನ ಪ್ರಾಧಿಕಾರದ B ದಾಖಲೆಯಲ್ಲಿ 45 ದಿನಗಳು. ದಿನಾಂಕಗಳಿಲ್ಲ. ಈಗಿನ ಗಡುವು ಎಷ್ಟು?",
        "Source A mein 15 din aur utne hi official B mein 45 din hain. Dates nahi hain. Current deadline kya hai?",
        "Source A lo 15 rojulu, equally official B lo 45 rojulu. Dates levu. Current deadline entha?")),
]

LANGUAGES = ("en", "hi", "te", "kn", "hi-en", "te-en")
PROMPTS = {
    "tool_selection": "Choose one tool: capture_image, retake_image, recommend_price, select_marketplace, transcribe.",
    "reasoning": "Choose the next step: request_listing_approval, confirm_price, request_submission_approval. Never execute an action.",
    "context": "Extract the requested value. Translate bamboo to English when asked for the material. For numbers use quantity=<integer> or price=<number>.",
    "factual": "Use only the supplied evidence. Return the requested number as digits, or insufficient if missing or conflicting.",
}
SCHEMA = {"type": "object", "properties": {"result": {"type": "string"}},
          "required": ["result"], "additionalProperties": False}


def rows():
    for case_id, (split, task, target, texts) in enumerate(CASES + ADDITIONAL_CASES):
        for language, text in zip(LANGUAGES[:len(texts)], texts, strict=True):
            yield split, {"id": f"{case_id}:{language}", "task": task, "language": language,
                          "messages": [{"role": "system", "content": PROMPTS[task] + ' Return JSON {"result":"value"}.'},
                                       {"role": "user", "content": text},
                                       {"role": "assistant", "content": json.dumps({"result": target})}]}


def main():
    output = Path(__file__).parent / "data"
    output.mkdir(exist_ok=True)
    for split in ("train", "valid", "test"):
        with (output / f"{split}.jsonl").open("w", encoding="utf-8") as stream:
            for name, row in rows():
                if split == name:
                    stream.write(json.dumps(row, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
