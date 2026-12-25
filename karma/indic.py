"""The fixed questions and due dates, as typed in the ten Indian languages.

Everything is matched on whole words and whole sentences, so that a task is not taken for a question. Python's
\\b does not work here, because it does not count vowel signs as part of a word.
"""

import re
import unicodedata

from . import i18n

# Indian digits, and marks that people type or leave out as they like.
DIGITS = {ord(c): str(unicodedata.digit(c)) for c in map(chr, range(0x0900, 0x0D80)) if unicodedata.category(c) == "Nd"}
DROPPED = dict.fromkeys(map(ord, "\u093c\u09bc\u0a3c\u0b3c\u200b\u200c\u200d"))
INDIAN = re.compile("[\u0900-\u0d7f]")


def plain(text):
    text = unicodedata.normalize("NFD", text.lower().replace("\u2019", "'")).translate(DROPPED).translate(DIGITS)
    text = text.replace("\u0901", "\u0902")  # chandrabindu as anusvara
    return " ".join(re.sub(r"[\s,!?;\"()\u0964\u0965]+|\.(?!\d)", " ", text).split())


def phrases(*groups):
    return {plain(p) for group in groups for p in group.split("|") if p.strip()}


# ---------- questions ----------

# What the screen itself offers to say, in whatever way each table puts it.
ON_SCREEN = {"What can you do?": "help", "What's on my list?": "list", "What's new?": "brief", "Good morning": "brief",
             "What's due?": "due", "What have you sent?": "sent", "What have you done lately?": "log",
             "Add a folder": "places", "Connect an app": "apps"}

ASKED = {
    "help": phrases(
        "मदद|मदद करो|मदद करें|आप क्या कर सकते हैं|तुम क्या क्या कर सकते हो|आप क्या क्या कर सकते हैं",
        "সাহায্য|সাহায্য করো|আপনি কী করতে পারেন|তুমি কি করতে পারো",
        "મદદ|મદદ કરો|તમે શું કરી શકો છો|તું શું કરી શકે છે",
        "ಸಹಾಯ|ಸಹಾಯ ಮಾಡಿ|ನೀವು ಏನು ಮಾಡಬಹುದು|ನೀನು ಏನು ಮಾಡಬಲ್ಲೆ",
        "സഹായം|സഹായിക്കൂ|നിങ്ങൾക്ക് എന്ത് ചെയ്യാൻ കഴിയും|നിനക്ക് എന്ത് ചെയ്യാനാകും",
        "मदत|मदत करा|तू काय करू शकतोस|तुम्ही काय करू शकता",
        "ସାହାଯ୍ୟ|ସାହାଯ୍ୟ କର|ତୁମେ କଣ କରିପାରିବ|ଆପଣ କଣ କରିପାରିବେ",
        "ਮਦਦ|ਮਦਦ ਕਰੋ|ਤੁਸੀਂ ਕੀ ਕਰ ਸਕਦੇ ਹੋ",
        "உதவி|உதவுங்கள்|நீங்கள் என்ன செய்ய முடியும்|உன்னால் என்ன செய்ய முடியும்",
        "సహాయం|సహాయం చేయండి|మీరు ఏమి చేయగలరు|నువ్వు ఏం చేయగలవు"),
    "list": phrases(
        "सूची|मेरी सूची|सूची दिखाओ|मेरी सूची दिखाओ|मेरी लिस्ट|लिस्ट दिखाओ|मेरे काम|मेरे काम दिखाओ|क्या क्या बाकी है|क्या बाकी है",
        "তালিকা|আমার তালিকা|তালিকা দেখাও|আমার কাজ|আমার কাজ দেখাও|কী কী বাকি|আর কী বাকি",
        "યાદી|મારી યાદી|યાદી બતાવો|મારાં કામ|મારા કામ બતાવો|શું બાકી છે",
        "ಪಟ್ಟಿ|ನನ್ನ ಪಟ್ಟಿ|ಪಟ್ಟಿ ತೋರಿಸು|ನನ್ನ ಕೆಲಸಗಳು|ಏನು ಬಾಕಿ ಇದೆ",
        "പട്ടിക|എന്റെ പട്ടിക|പട്ടിക കാണിക്കൂ|എന്റെ ജോലികൾ|എന്താണ് ബാക്കി",
        "यादी|माझी यादी|यादी दाखव|माझी कामं|माझी कामे|काय बाकी आहे",
        "ତାଲିକା|ମୋ ତାଲିକା|ତାଲିକା ଦେଖାଅ|ମୋ କାମ|କଣ ବାକି ଅଛି",
        "ਸੂਚੀ|ਮੇਰੀ ਸੂਚੀ|ਸੂਚੀ ਦਿਖਾਓ|ਮੇਰੇ ਕੰਮ|ਕੀ ਬਾਕੀ ਹੈ",
        "பட்டியல்|என் பட்டியல்|பட்டியலைக் காட்டு|என் பணிகள்|என்ன மீதம் உள்ளது",
        "జాబితా|నా జాబితా|జాబితా చూపించు|నా పనులు|ఏం మిగిలింది"),
    "due": phrases(
        "क्या जमा करना है|डेडलाइन|मेरी डेडलाइन|अंतिम तारीखें",
        "কী জমা দিতে হবে|ডেডলাইন|আমার ডেডলাইন",
        "શું જમા કરવાનું છે|ડેડલાઇન|મારી ડેડલાઇન",
        "ಏನು ಸಲ್ಲಿಸಬೇಕು|ಡೆಡ್‌ಲೈನ್|ಗಡುವುಗಳು",
        "എന്താണ് സമർപ്പിക്കേണ്ടത്|ഡെഡ്‌ലൈൻ|സമയപരിധികൾ",
        "काय जमा करायचं आहे|डेडलाइन|अंतिम तारखा",
        "କଣ ଦାଖଲ କରିବାକୁ ଅଛି|ଡେଡଲାଇନ୍",
        "ਕੀ ਜਮ੍ਹਾਂ ਕਰਨਾ ਹੈ|ਡੈੱਡਲਾਈਨ",
        "என்ன சமர்ப்பிக்க வேண்டும்|காலக்கெடு|கெடுக்கள்",
        "ఏం సమర్పించాలి|డెడ్‌లైన్|గడువులు"),
    "brief": phrases(
        "नमस्ते|शुभ प्रभात|आज क्या है|क्या नया है",
        "সুপ্রভাত|নতুন কী|আজ কী আছে",
        "સુપ્રભાત|શું નવું છે|આજે શું છે",
        "ಶುಭೋದಯ|ಹೊಸದೇನು|ಇಂದು ಏನಿದೆ",
        "സുപ്രഭാതം|പുതിയതെന്താണ്|ഇന്ന് എന്താണ്",
        "सुप्रभात|नवीन काय|आज काय आहे",
        "ଶୁଭ ସକାଳ|ନୂଆ କଣ|ଆଜି କଣ ଅଛି",
        "ਸ਼ੁਭ ਸਵੇਰ|ਨਵਾਂ ਕੀ ਹੈ|ਅੱਜ ਕੀ ਹੈ",
        "காலை வணக்கம்|புதியது என்ன|இன்று என்ன",
        "శుభోదయం|కొత్తది ఏమిటి|ఈరోజు ఏముంది"),
    "log": phrases(
        "तुमने क्या किया|आपने क्या किया|आज तुमने क्या किया|मैंने क्या किया|आज मैंने क्या किया",
        "তুমি কী করেছ|আজ তুমি কী করলে|আমি কী করেছি",
        "તમે શું કર્યું|આજે તેં શું કર્યું|મેં શું કર્યું",
        "ನೀನು ಏನು ಮಾಡಿದೆ|ಇಂದು ನೀನು ಏನು ಮಾಡಿದೆ|ನಾನು ಏನು ಮಾಡಿದೆ",
        "നീ എന്ത് ചെയ്തു|ഇന്ന് നീ എന്ത് ചെയ്തു|ഞാൻ എന്ത് ചെയ്തു",
        "तू काय केलंस|आज तू काय केलंस|मी काय केलं",
        "ତୁମେ କଣ କଲ|ଆଜି ତୁମେ କଣ କଲ|ମୁଁ କଣ କଲି",
        "ਤੂੰ ਕੀ ਕੀਤਾ|ਤੁਸੀਂ ਕੀ ਕੀਤਾ|ਮੈਂ ਕੀ ਕੀਤਾ",
        "நீ என்ன செய்தாய்|இன்று நீ என்ன செய்தாய்|நான் என்ன செய்தேன்",
        "నువ్వు ఏం చేశావు|ఈరోజు నువ్వు ఏం చేశావు|నేను ఏం చేశాను"),
    "sent": phrases(
        "आपने क्या भेजा है|तुमने क्या भेजा|प्राइवेसी|निजता",
        "আপনি কী পাঠিয়েছেন|তুমি কী পাঠালে|গোপনীয়তা",
        "તમે શું મોકલ્યું છે|ગોપનીયતા",
        "ನೀವು ಏನು ಕಳುಹಿಸಿದ್ದೀರಿ|ಗೌಪ್ಯತೆ",
        "നിങ്ങൾ എന്താണ് അയച്ചത്|സ്വകാര്യത",
        "तुम्ही काय पाठवलं|गोपनीयता",
        "ଆପଣ କଣ ପଠାଇଛନ୍ତି|ଗୋପନୀୟତା",
        "ਤੁਸੀਂ ਕੀ ਭੇਜਿਆ ਹੈ|ਗੋਪਨੀਯਤਾ|ਪਰਦੇਦਾਰੀ",
        "நீங்கள் என்ன அனுப்பினீர்கள்|தனியுரிமை",
        "మీరు ఏం పంపారు|గోప్యత"),
    "places": phrases(
        "फ़ोल्डर जोड़ो|फ़ोल्डर बदलें|तुम कहाँ देखते हो|आप कहाँ देखते हैं",
        "ফোল্ডার যোগ করো|ফোল্ডার বদলাও|তুমি কোথায় দেখো",
        "ફોલ્ડર ઉમેરો|ફોલ્ડર બદલો|તમે ક્યાં જુઓ છો",
        "ಫೋಲ್ಡರ್ ಸೇರಿಸು|ಫೋಲ್ಡರ್ ಬದಲಿಸು|ನೀವು ಎಲ್ಲಿ ನೋಡುತ್ತೀರಿ",
        "ഫോൾഡർ ചേർക്കൂ|ഫോൾഡർ മാറ്റൂ|നിങ്ങൾ എവിടെയാണ് നോക്കുന്നത്",
        "फोल्डर जोडा|फोल्डर बदला|तू कुठे पाहतोस",
        "ଫୋଲ୍ଡର ଯୋଡ|ଫୋଲ୍ଡର ବଦଳାଅ|ତୁମେ କେଉଁଠି ଦେଖୁଛ",
        "ਫੋਲਡਰ ਜੋੜੋ|ਫੋਲਡਰ ਬਦਲੋ|ਤੁਸੀਂ ਕਿੱਥੇ ਦੇਖਦੇ ਹੋ",
        "கோப்புறையைச் சேர்|கோப்புறையை மாற்று|நீ எங்கே பார்க்கிறாய்",
        "ఫోల్డర్ చేర్చు|ఫోల్డర్ మార్చు|మీరు ఎక్కడ చూస్తారు"),
    "apps": phrases("प्लगइन|ऐप जोड़ें|প্লাগইন|પ્લગઇન|ಪ್ಲಗಿನ್|പ്ലഗിൻ|प्लगइन्स|ପ୍ଲଗଇନ୍|ਪਲੱਗਇਨ|செருகுநிரல்கள்|ప్లగిన్లు"),
    "loose": phrases("अधूरे काम|অসমাপ্ত কাজ|અધૂરાં કામ|ಅಪೂರ್ಣ ಕೆಲಸಗಳು|പൂർത്തിയാകാത്ത ജോലികൾ|अपूर्ण कामे|ଅଧୁରା କାମ|ਅਧੂਰੇ ਕੰਮ|முடிக்காத வேலைகள்|అసంపూర్తి పనులు"),
    "proof": phrases(
        "क्यों|सबूत|सबूत दिखाओ|কেন|প্রমাণ|প্রমাণ দেখাও|કેમ|પુરાવો|પુરાવો બતાવો|ಏಕೆ|ಪುರಾವೆ|ಪುರಾವೆ ತೋರಿಸು|എന്തുകൊണ്ട്|തെളിവ്|തെളിവ് കാണിക്കൂ",
        "का|पुरावा|पुरावा दाखव|କାହିଁକି|ପ୍ରମାଣ|ପ୍ରମାଣ ଦେଖାଅ|ਕਿਉਂ|ਸਬੂਤ|ਸਬੂਤ ਦਿਖਾਓ|ஏன்|ஆதாரம்|ஆதாரத்தைக் காட்டு|ఎందుకు|రుజువు|రుజువు చూపించు"),
}

# "Why did you tick ...": a word for why, and later or earlier one for "ticked".
WHY = [(plain(why), plain(ticked)) for why, ticked in (
    ("क्यों", "टिक किया"), ("क्यों", "टिक लगाया"), ("কেন", "টিক দিলে"), ("কেন", "টিক দিয়েছ"), ("કેમ", "ટિક કર્યું"),
    ("ಏಕೆ", "ಟಿಕ್ ಮಾಡಿದೆ"), ("ಯಾಕೆ", "ಟಿಕ್ ಮಾಡಿದೆ"), ("എന്തിന്", "ടിക്ക് ചെയ്തു"), ("का", "टिक केलं"), ("କାହିଁକି", "ଟିକ୍ କଲ"),
    ("ਕਿਉਂ", "ਟਿੱਕ ਕੀਤਾ"), ("ஏன்", "டிக் செய்தாய்"), ("ఎందుకు", "టిక్ చేశావు"))]

# "Connect Gmail": the app's name in English, and the verb.
CONNECT = phrases("जोड़ो|जोड़ें|जोड़ दो|कनेक्ट करो|कनेक्ट करें|যুক্ত করো|যুক্ত করুন|কানেক্ট করো|જોડો|કનેક્ટ કરો|ಜೋಡಿಸು|ಜೋಡಿಸಿ|ಕನೆಕ್ಟ್ ಮಾಡು",
                  "ബന്ധിപ്പിക്കൂ|കണക്റ്റ് ചെയ്യൂ|जोडा|जोड|कनेक्ट कर|ଯୋଡ|ଯୋଡନ୍ତୁ|ਜੋੜੋ|ਕਨੈਕਟ ਕਰੋ|இணை|இணைக்கவும்|కలుపు|కలపండి|కనెక్ట్ చేయి")
APPS = r"(gmail|github|gitlab|moodle|calendar|classroom|drive|docs|codeforces|leetcode|canvas|notion|todoist|kaggle)"
GREETING = re.compile("^(%s)(?: |$)" % "|".join(map(re.escape, phrases("karma|कर्मा|কর্মা|કર્મા|ಕರ್ಮ|കർമ|କର୍ମ|ਕਰਮਾ|கர்மா|కర్మ"))))


def question(text):
    """Which question to Karma this is, or None."""
    if not INDIAN.search(text):
        return None
    said = plain(text)
    said = GREETING.sub("", said) or said
    for code in i18n.LANGUAGES:
        table = i18n.table(code) if code != "en" else {}
        for english, kind in ON_SCREEN.items():
            if english in table and said == plain(table[english]):
                return kind
    if kind := next((kind for kind, forms in ASKED.items() if said in forms), None):
        return kind
    if any(re.fullmatch(f"{APPS} (को )?{re.escape(verb)}", said) for verb in CONNECT):
        return "apps"
    spaced = f" {said} "
    return "proof" if any(f" {why} " in spaced and f" {ticked} " in spaced for why, ticked in WHY) else None


# ---------- the daily brief ----------

BRIEF = phrases("brief|ब्रीफ|ब्रीफ़िंग|ব্রিফ|ব্রিফিং|બ્રીફ|ಬ್ರೀಫ್|ബ്രീഫ്|ब्रीफिंग|ବ୍ରିଫ୍|ਬ੍ਰੀਫ|ப்ரீஃப்|బ్రీఫ్")
SUMMARY = phrases("सार|সারাংশ|સારાંશ|ಸಾರಾಂಶ|സംഗ്രഹം|सारांश|ସାରାଂଶ|ਸਾਰ|சுருக்கம்|సారాంశం")
FOR_ME = phrases("मुझे|रोज़|हर दिन|আমাকে|রোজ|প্রতিদিন|મને|રોજ|ನನಗೆ|ಪ್ರತಿದಿನ|എനിക്ക്|ദിവസവും|मला|दररोज|रोज|ମୋତେ|ପ୍ରତିଦିନ|ਮੈਨੂੰ|ਰੋਜ਼|எனக்கு|தினமும்|నాకు|రోజూ",
                 "हर|প্রতি|દર|ಪ್ರತಿ|എല്ലാ|ਹਰ")
MORNING = phrases("सुबह|সকাল|সকালে|સવારે|ಬೆಳಿಗ್ಗೆ|രാവിലെ|सकाळी|ସକାଳେ|ਸਵੇਰੇ|காலை|ఉదయం")
EVENING = phrases("शाम|रात|সন্ধ্যা|সন্ধ্যায়|রাত|સાંજે|રાત્રે|ಸಂಜೆ|ರಾತ್ರಿ|വൈകിട്ട്|വൈകുന്നേരം|രാത്രി|संध्याकाळी|रात्री|ସନ୍ଧ୍ୟାରେ|ରାତିରେ|ਸ਼ਾਮ|ਸ਼ਾਮੀਂ|ਰਾਤ|மாலை|இரவு|సాయంత్రం|రాత్రి")
STOP = phrases("बंद|मत|বন্ধ|বন্ধ করো|બંધ|ನಿಲ್ಲಿಸು|ನಿಲ್ಲಿಸಿ|ಬೇಡ|നിർത്തൂ|വേണ്ട|बंद|नको|ବନ୍ଦ|ਬੰਦ|நிறுத்து|வேண்டாம்|ఆపు|ఆపండి|వద్దు")
FILLER = phrases("का|को|दिन|बजे|पर|भेजो|भेजें|दो|दें|करो|करें|দিন|টায়|টার সময়|পাঠাও|দাও|করো|করুন|દિવસે|વાગ્યે|મોકલો|આપો|કરો|ದಿನ|ಗಂಟೆಗೆ|ಕಳುಹಿಸು|ಕಳುಹಿಸಿ|ಕೊಡು|ಮಾಡು|മണിക്ക്|അയയ്ക്കൂ|തരൂ|ചെയ്യൂ",
                 "वाजता|पाठव|पाठवा|दे|द्या|कर|करा|ଟାରେ|ପଠାଅ|ଦିଅ|କର|ਵਜੇ|ਭੇਜੋ|ਦਿਓ|ਕਰੋ|ਦਾ|மணிக்கு|அனுப்பு|கொடு|செய்|గంటలకు|పంపు|పంపండి|ఇవ్వు|చేయి|చేయండి")


def brief_time(text):
    """As engine.brief_time: HH:MM, "" for never, or None. Every word has to be one that belongs in such a request."""
    if not INDIAN.search(text):
        return None
    said = f" {plain(text)} "
    found = {}
    for name, forms in (("brief", BRIEF), ("summary", SUMMARY), ("me", FOR_ME), ("am", MORNING), ("pm", EVENING), ("stop", STOP), ("filler", FILLER)):
        for form in sorted(forms, key=len, reverse=True):
            if f" {form} " in said:
                said, found[name] = said.replace(f" {form} ", " "), True
    hours = re.findall(r"(?<= )(\d{1,2})(?:[:.](\d\d))?(?= )", said)
    rest = re.sub(r"(?<= )\d{1,2}(?:[:.]\d\d)?(?= )", "", said).split()
    if rest or not (found.get("brief") or found.get("summary") and found.get("me")):
        return None
    if found.get("stop"):
        return None if hours else ""
    if len(hours) != 1:
        return None
    hour, minute = int(hours[0][0]), int(hours[0][1] or 0)
    if found.get("pm") and 1 <= hour < 12:
        hour += 12
    return f"{hour:02}:{minute:02}" if hour < 24 and minute < 60 else None


# ---------- due dates ----------
# Each date found is said again in English, for ahead.deadline to work out.

DAY_AFTER = phrases("परसों|পরশু|પરમ દિવસે|ನಾಡಿದ್ದು|മറ്റന്നാൾ|परवा|ପରଦିନ|ପରଶୁ|ਪਰਸੋਂ|நாளை மறுநாள்|ఎల్లుండి")
TOMORROW = phrases("कल|আগামীকাল|কাল|আসছে কাল|આવતીકાલે|કાલે|આવતીકાલ|ನಾಳೆ|നാളെ|उद्या|ଆସନ୍ତାକାଲି|କାଲି|ਕੱਲ੍ਹ|ਭਲਕੇ|நாளை|రేపు")
TODAY = phrases("आज|আজ|আজই|આજે|ಇಂದು|ಇವತ್ತು|ഇന്ന്|ଆଜି|ਅੱਜ|இன்று|ఈరోజు|ఈ రోజు|నేడు")
# A day followed by one of these belongs to something else: "today's notes".
OF = phrases("का|के|की|का ही|এর|નું|ની|નો|ના|चा|ची|चे|च्या|ର|ਦਾ|ਦੇ|ਦੀ")

# A cue says "by": as a word of its own, or stuck to the end of the day's name.
BY = phrases("तक|से पहले|के पहले|को|মধ্যে|এর মধ্যে|আগে|સુધી|સુધીમાં|પહેલાં|ಒಳಗೆ|ಮೊದಲು|വരെ|മുമ്പ്|അകം|पर्यंत|आधी|पूर्वी|ରେ|ସୁଦ୍ଧା|ପୂର୍ବରୁ|ଆଗରୁ|ਤੱਕ|ਤੋਂ ਪਹਿਲਾਂ|ਨੂੰ|வரை|முன்|முன்பு|குள்|లోపు|లోగా|కల్లా|వరకు|ముందు")
STUCK = tuple(plain(end) for end in ("க்குள்", "க்கு", "யோடு", "ക്കകം", "ക്കുള്ളിൽ", "ോടെ", "ಕ್ಕೆ", "ದೊಳಗೆ", "ರೊಳಗೆ", "पर्यंत"))
GENITIVE = phrases("ের|ದ|ರ")  # "of Monday", when "by" comes as the next word
VIRAMAS = "\u0b82\u0bcd\u0c4d\u0ccd\u0d4d"


def table(names):
    """{each way of writing it: its number} from lines of names, one line for each month or weekday."""
    return {plain(form): number for number, line in enumerate(names) for form in line.split("|")}


WEEKDAYS = table((
    "monday|सोमवार|সোমবার|સોમવાર|ಸೋಮವಾರ|തിങ്കളാഴ്ച|തിങ്കൾ|ସୋମବାର|ਸੋਮਵਾਰ|திங்கள்|திங்கட்கிழமை|సోమవారం",
    "tuesday|मंगलवार|মঙ্গলবার|મંગળવાર|ಮಂಗಳವಾರ|ചൊവ്വാഴ്ച|ചൊവ്വ|मंगळवार|ମଙ୍ଗଳବାର|ਮੰਗਲਵਾਰ|செவ்வாய்|செவ்வாய்க்கிழமை|మంగళవారం",
    "wednesday|बुधवार|বুধবার|બુધવાર|ಬುಧವಾರ|ബുധനാഴ്ച|ബുധൻ|ବୁଧବାର|ਬੁੱਧਵਾਰ|புதன்|புதன்கிழமை|బుధవారం",
    "thursday|गुरुवार|बृहस्पतिवार|বৃহস্পতিবার|ગુરુવાર|ಗುರುವಾರ|വ്യാഴാഴ്ച|വ്യാഴം|गुरूवार|ଗୁରୁବାର|ਵੀਰਵਾਰ|வியாழன்|வியாழக்கிழமை|గురువారం",
    "friday|शुक्रवार|শুক্রবার|શુક્રવાર|ಶುಕ್ರವಾರ|വെള്ളിയാഴ്ച|വെള്ളി|ଶୁକ୍ରବାର|ਸ਼ੁੱਕਰਵਾਰ|வெள்ளி|வெள்ளிக்கிழமை|శుక్రవారం",
    "saturday|शनिवार|শনিবার|શનિવાર|ಶನಿವಾರ|ശനിയാഴ്ച|ശനി|ଶନିବାର|ਸ਼ਨੀਵਾਰ|ਸ਼ਨਿੱਚਰਵਾਰ|சனி|சனிக்கிழமை|శనివారం",
    "sunday|रविवार|इतवार|রবিবার|રવિવાર|ಭಾನುವಾರ|ഞായറാഴ്ച|ഞായർ|ରବିବାର|ਐਤਵਾਰ|ஞாயிறு|ஞாயிற்றுக்கிழமை|ఆదివారం"))
MONTHS = table((
    "जनवरी|জানুয়ারি|જાન્યુઆરી|ಜನವರಿ|ജനുവരി|जानेवारी|ଜାନୁଆରୀ|ਜਨਵਰੀ|ஜனவரி|జనవరి",
    "फ़रवरी|ফেব্রুয়ারি|ફેબ્રુઆરી|ಫೆಬ್ರವರಿ|ഫെബ്രുവരി|फेब्रुवारी|ଫେବୃଆରୀ|ਫ਼ਰਵਰੀ|பிப்ரவரி|ఫిబ్రవరి",
    "मार्च|মার্চ|માર્ચ|ಮಾರ್ಚ್|മാർച്ച്|ମାର୍ଚ୍ଚ|ਮਾਰਚ|மார்ச்|మార్చి",
    "अप्रैल|এপ্রিল|એપ્રિલ|ಏಪ್ರಿಲ್|ഏപ്രിൽ|एप्रिल|ଅପ୍ରେଲ|ਅਪ੍ਰੈਲ|ஏப்ரல்|ఏప్రిల్",
    "मई|মে|મે|ಮೇ|മേയ്|मे|ମଇ|ਮਈ|மே|మే",
    "जून|জুন|જૂન|ಜೂನ್|ജൂൺ|ଜୁନ|ਜੂਨ|ஜூன்|జూన్",
    "जुलाई|জুলাই|જુલાઈ|ಜುಲೈ|ജൂലൈ|जुलै|ଜୁଲାଇ|ਜੁਲਾਈ|ஜூலை|జూలై",
    "अगस्त|আগস্ট|ઑગસ્ટ|ಆಗಸ್ಟ್|ഓഗസ്റ്റ്|ऑगस्ट|ଅଗଷ୍ଟ|ਅਗਸਤ|ஆகஸ்ட்|ఆగస్టు",
    "सितंबर|সেপ্টেম্বর|સપ્ટેમ્બર|ಸೆಪ್ಟೆಂಬರ್|സെപ്റ്റംബർ|सप्टेंबर|ସେପ୍ଟେମ୍ବର|ਸਤੰਬਰ|செப்டம்பர்|సెప్టెంబర్",
    "अक्तूबर|अक्टूबर|অক্টোবর|ઑક્ટોબર|ಅಕ್ಟೋಬರ್|ഒക്ടോബർ|ऑक्टोबर|ଅକ୍ଟୋବର|ਅਕਤੂਬਰ|அக்டோபர்|అక్టోబర్",
    "नवंबर|নভেম্বর|નવેમ્બર|ನವೆಂಬರ್|നവംബർ|नोव्हेंबर|ନଭେମ୍ବର|ਨਵੰਬਰ|நவம்பர்|నవంబర్",
    "दिसंबर|ডিসেম্বর|ડિસેમ્બર|ಡಿಸೆಂಬರ್|ഡിസംബർ|डिसेंबर|ଡିସେମ୍ବର|ਦਸੰਬਰ|டிசம்பர்|డిసెంబర్"))
ENGLISH_DAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
ENGLISH_MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")

WEEK = phrases("इस हफ़्ते|इस सप्ताह|হপ্তার শেষে|এই সপ্তাহে|এই সপ্তাহের|આ અઠવાડિયે|આ અઠવાડિયા|ಈ ವಾರ|ಈ ವಾರದ|ഈ ആഴ്ച|या आठवड्यात|या आठवड्या|ଏହି ସପ୍ତାହ|ਇਸ ਹਫ਼ਤੇ|இந்த வாரம்|இந்த வார|ఈ వారం")
MONTH_END = phrases("महीने के अंत|महीने के आखिर|মাসের শেষে|মাসের শেষ|મહિનાના અંત|ತಿಂಗಳ ಕೊನೆ|ಕೊನೆಯೊಳಗೆ ತಿಂಗಳ|മാസാവസാനം|महिनाअखेर|महिन्याच्या शेवट|ମାସ ଶେଷ|ਮਹੀਨੇ ਦੇ ਅੰਤ|ਮਹੀਨੇ ਦੇ ਅਖੀਰ|மாத இறுதி|நெల ஆఖరు|నెలాఖరు")
# "In 3 days": the word for days or weeks, with "within" already in it or after it.
IN_DAYS = phrases("दिन में|दिनों में|दिन के अंदर|দিনের মধ্যে|দিনে|દિવસમાં|ದಿನಗಳಲ್ಲಿ|ದಿನದಲ್ಲಿ|ದಿನಗಳೊಳಗೆ|ദിവസത്തിനുള്ളിൽ|ദിവസത്തിനകം|दिवसांत|दिवसात|ଦିନରେ|ଦିନ ଭିତରେ|ਦਿਨਾਂ ਵਿੱਚ|ਦਿਨ ਵਿੱਚ|நாட்களில்|நாட்களுக்குள்|రోజుల్లో|రోజులలో")
IN_WEEKS = phrases("हफ़्ते में|हफ़्तों में|सप्ताह में|সপ্তাহের মধ্যে|সপ্তাহে|અઠવાડિયામાં|ವಾರಗಳಲ್ಲಿ|ವಾರದಲ್ಲಿ|ആഴ്ചയ്ക്കുള്ളിൽ|ആഴ്ചയ്ക്കകം|आठवड्यांत|आठवड्यात|ସପ୍ତାହରେ|ਹਫ਼ਤਿਆਂ ਵਿੱਚ|ਹਫ਼ਤੇ ਵਿੱਚ|வாரங்களில்|வாரத்தில்|వారాల్లో|వారంలో")
OCLOCK = phrases("बजे|টার|টা|টায়|વાગ્યા|વાગ્યે|ಗಂಟೆ|ಗಂಟೆಗೆ|ഗണ്ടെ|മണി|മണിക്ക്|वाजेपर्यंत|वाजता|वाजे|ଟା|ଟାରେ|ਵਜੇ|மணி|மணிக்கு|మணிకి|గంటల|గంటలకు|గంటలకల్లా")


def has(said, forms):
    return any(f" {form} " in said for form in forms)


def cued(word, after, names):
    """The number of the name this word is, if it is followed by "by", carries it, or ends the sentence."""
    follows = any(after == by or after.startswith(by + " ") for by in BY)
    if word in names:
        return names[word] if not after or follows else None
    for name, number in names.items():
        stem = name.rstrip(VIRAMAS)  # the last vowel-killer goes when an ending is stuck on
        if len(stem) < 3 or not word.startswith(stem) or len(word) > len(name) + 8:
            continue
        if any(word.endswith(end) for end in STUCK) or follows and word[len(name):] in GENITIVE:
            return number
    return None


def in_english(text):
    """The due dates in this sentence, in English words, or ""."""
    if not INDIAN.search(text):
        return ""
    words = plain(text).split()
    said, found = f" {' '.join(words)} ", []
    for i, word in enumerate(words):
        after = " ".join(words[i + 1:i + 3])
        number = words[i - 1] if i and re.fullmatch(r"\d{1,2}", words[i - 1]) else None
        month = MONTHS.get(word, cued(word, "x", MONTHS))
        if month is not None and (number or i + 1 < len(words) and re.fullmatch(r"\d{1,2}", words[i + 1])):
            found.append(f"by {number or words[i + 1]} {ENGLISH_MONTHS[month]}")
        elif (weekday := cued(word, after, WEEKDAYS)) is not None:
            found.append(f"by {ENGLISH_DAYS[weekday]}")
    if has(said, DAY_AFTER):
        found.append("day after tomorrow")
    else:
        for forms, english in ((TOMORROW, "tomorrow"), (TODAY, "today")):
            if any(f" {form} " in said and not any(f" {form} {of} " in said for of in OF) for form in forms):
                found.append(english)
                break
    if has(said, WEEK):
        found.append("by the end of the week")
    if has(said, MONTH_END) or any(f" {form}" in said for form in MONTH_END):
        found.append("end of the month")
    for forms, unit in ((IN_DAYS, "days"), (IN_WEEKS, "weeks")):
        for form in forms:
            if count := re.search(rf" (\d{{1,2}}) {re.escape(form)}", said):
                found.append(f"in {count[1]} {unit}")
                break
    for form in OCLOCK:
        if hour := re.search(rf" (1[0-2]|0?[1-9])(?:[:.]([0-5]\d))? ?{re.escape(form)}(?= )", said):
            morning = has(said, MORNING)
            half = "am" if morning else "pm" if has(said, EVENING) or int(hour[1]) < 8 or int(hour[1]) == 12 else "am"
            found.append(f"by {hour[1]}{':' + hour[2] if hour[2] else ''} {half}")
            break
    return " . ".join(found)
