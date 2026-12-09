"""Transparent red-flag detector. Used with the ML score so the explanation can name concrete signals."""
import re

FLAGS = {
    "Creates urgency or a deadline": r"(?i)\b(urgent|immediately|within \d+ (hours?|hrs?|minutes?)|last chance|expires? today|today only|abhi|turant)\b",
    "Threatens account block or legal action": r"(?i)\b(block(ed)?|suspend(ed)?|deactivat\w+|freez\w+|arrest|legal action|police|cbi|fir|disconnect\w*)\b",
    "Asks for OTP, PIN, CVV or password": r"(?i)\b(share|send|enter|tell|give).{0,25}\b(otp|pin|cvv|password)\b|\b(otp|pin|cvv)\b.{0,20}\b(share|send)\b",
    "Asks you to pay a fee to receive something": r"(?i)\b(registration|processing|refundable|security|clearance|delivery|customs)\s+(fee|charge|deposit)\b|\bpay\b.{0,30}\b(to (receive|claim|release))\b",
    "Promises a prize, lottery or guaranteed returns": r"(?i)\b(lottery|lucky draw|you (have )?won|prize|cashback of|guaranteed (returns?|profit)|double your money)\b",
    "Contains a suspicious link": r"(?i)https?://\S+|\b\w+\.(xyz|top|click|info|icu|shop|online|site)\b|\bbit\.ly/\S+",
    "Asks you to install an app or APK": r"(?i)\b(install|download).{0,25}(apk|app|anydesk|teamviewer|quicksupport)\b|\.apk\b",
    "Pretends to be a bank, KYC or government update": r"(?i)\b(kyc|pan (card )?(update|verification)|aadhaar (update|link)|bank (account )?(verification|update))\b",
    "Offers a job or loan with an upfront payment": r"(?i)\b(work from home|part[- ]time job|earn \S+ per (day|hour)|instant loan|loan approved|pre-?approved)\b",
}
# Hindi / Gujarati keywords (no \b: word boundaries are unreliable around Indic vowel signs).
_INDIC = {
    "Creates urgency or a deadline": "तुरंत|अभी|आज ही|आज रात|जल्दी|आखिरी मौका|તરત|હમણાં|આજે જ|છેલ્લી તક",
    "Threatens account block or legal action": "ब्लॉक|बंद हो|सस्पेंड|गिरफ्तार|कानूनी कार्रवाई|पुलिस|बिजली.{0,10}कट|બ્લોક|બંધ થઈ|સસ્પેન્ડ|ધરપકડ|કાનૂની કાર્યવાહી|પોલીસ",
    "Asks for OTP, PIN, CVV or password": "(ओटीपी|ओ टी पी|पिन|सीवीवी|पासवर्ड).{0,20}(शेयर|बताएं|बताओ|भेजें|भेजिए|दें)|(शेयर|बताएं|भेजें).{0,20}(ओटीपी|पिन|पासवर्ड)|(ઓટીપી|પિન|પાસવર્ડ).{0,20}(શેર|જણાવો|મોકલો|આપો)|(શેર|મોકલો).{0,20}(ઓટીપી|પિન|પાસવર્ડ)",
    "Asks you to pay a fee to receive something": "(रजिस्ट्रेशन|प्रोसेसिंग|सिक्योरिटी|डिलीवरी|कस्टम).{0,6}(फीस|शुल्क|चार्ज|जमा)|(રજીસ્ટ્રેશન|પ્રોસેસિંગ|સિક્યોરિટી|ડિલિવરી|કસ્ટમ).{0,6}(ફી|ચાર્જ|શુલ્ક|ડિપોઝિટ)",
    "Promises a prize, lottery or guaranteed returns": "लॉटरी|इनाम|जीत(ा|ी|े) (है|हैं)|बधाई हो|गारंटीड|दोगुना|લોટરી|ઇનામ|જીત્યા|અભિનંદન|ગેરંટી|બમણા",
    "Pretends to be a bank, KYC or government update": "केवाईसी|केवाइसी|आधार (अपडेट|लिंक)|पैन (कार्ड )?(अपडेट|वेरिफ)|બેંક (ખાતું )?વેરિફ|કેવાયસી|આધાર (અપડેટ|લિંક)|પાન (કાર્ડ )?(અપડેટ|વેરિફ)",
    "Offers a job or loan with an upfront payment": "वर्क फ्रॉम होम|घर बैठे कमाएं|लोन (मंजूर|पास)|इंस्टेंट लोन|ઘરે બેઠા કમાઓ|લોન (મંજૂર|પાસ)|ઇન્સ્ટન્ટ લોન",
}
for _k, _v in _INDIC.items():
    FLAGS[_k] = FLAGS[_k] + "|" + _v

_COMPILED = {k: re.compile(v) for k, v in FLAGS.items()}


def find_flags(text: str) -> list[str]:
    return [name for name, pat in _COMPILED.items() if pat.search(text)]