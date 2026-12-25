import unittest
from datetime import datetime

from karma import engine, i18n, indic
from tests.test_ahead import on

FRIDAY = datetime(2026, 12, 25, 21, 0).timestamp()


class Questions(unittest.TestCase):
    def test_what_the_screen_offers_is_understood_in_every_language(self):
        for code in i18n.LANGUAGES:
            for english, kind in indic.ON_SCREEN.items():
                said = i18n.table(code).get(english)
                if said and indic.INDIAN.search(said):
                    with self.subTest(code=code, english=english):
                        self.assertEqual(engine.question(said), kind)

    def test_typed_in_other_words(self):
        said = {"मेरी सूची दिखाओ": "list", "कर्मा, क्या बाकी है?": "list", "আমার তালিকা": "list", "પુરાવો બતાવો": "proof", "ನೀನು ಏನು ಮಾಡಿದೆ": "log",
                "സ്വകാര്യത": "sent", "मदत करा": "help", "ତାଲିକା ଦେଖାଅ": "list", "Gmail ਜੋੜੋ": "apps", "GitHub ஐ": None,
                "Gmail இணை": "apps", "శుభోదయం": "brief", "रिज़्यूमे वाला क्यों टिक किया?": "proof", "फ़ोल्डर जोड़ो": "places", "फोल्डर जोडो": "places"}
        self.assertEqual({q: engine.question(q) for q in said}, said)

    def test_tasks_stay_tasks(self):
        for text in ("मेरी सूची को ईमेल से भेजना है", "रिपोर्ट पर सबूत जोड़ो", "আমার তালিকা আপডেট করতে হবে", "என் பட்டியலை அனுப்ப வேண்டும்", "बॉस को सार भेजो",
                     "8 बजे बॉस को सार भेजो", "ब्रीफ़ पूरा करना है"):
            with self.subTest(text=text):
                self.assertEqual((engine.question(text), engine.brief_time(text)), (None, None))

    def test_asking_for_the_brief_at_a_time(self):
        said = {"मुझे रोज़ सुबह 8 बजे सार भेजो": "08:00", "रोज़ शाम 6 बजे ब्रीफ़ दो": "18:00", "ब्रीफ़ बंद करो": "", "எனக்கு தினமும் காலை 9 மணிக்கு சுருக்கம் அனுப்பு": "09:00",
                "నాకు రోజూ ఉదయం 7 గంటలకు సారాంశం పంపు": "07:00"}
        self.assertEqual({q: engine.brief_time(q) for q in said}, said)


class Dates(unittest.TestCase):
    def test_due_dates(self):
        said = {
            "शुक्रवार तक रिपोर्ट पूरी करनी है": "2026-12-25 23:59", "कल रिपोर्ट भेजनी है": "2026-12-26 23:59", "परसों तक": "2026-12-27 23:59",
            "সোমবারের মধ্যে রিপোর্ট জমা দিতে হবে": "2026-12-28 23:59", "સોમવાર સુધીમાં રિપોર્ટ": "2026-12-28 23:59", "ನಾಳೆ ವರದಿ ಕಳುಹಿಸಬೇಕು": "2026-12-26 23:59",
            "തിങ്കളാഴ്ചയ്ക്കകം റിപ്പോർട്ട്": "2026-12-28 23:59", "सोमवारपर्यंत अहवाल": "2026-12-28 23:59", "ସୋମବାର ସୁଦ୍ଧା ରିପୋର୍ଟ": "2026-12-28 23:59",
            "ਸੋਮਵਾਰ ਤੱਕ ਰਿਪੋਰਟ": "2026-12-28 23:59", "திங்கட்கிழமைக்குள் அறிக்கை": "2026-12-28 23:59", "సోమవారం లోపు నివేదిక": "2026-12-28 23:59",
            "5 जनवरी तक फ़ीस भरनी है": "2027-01-05 23:59", "३ दिन में": "2026-12-28 23:59", "इस हफ़्ते खत्म करना है": "2026-12-27 23:59",
            "कल शाम 5 बजे तक": "2026-12-26 17:00", "நாளை காலை 10 மணிக்கு": "2026-12-26 10:00", "Friday तक": "2026-12-25 23:59",
        }
        self.assertEqual({text: on(text, FRIDAY) for text in said}, said)

    def test_words_that_only_look_like_a_date(self):
        for text in ("आज के नोट्स साफ़ करो", "रविवार अखबार के लिए लेख लिखो", "मेरा रिज़्यूमे अपडेट करना है", "3 मार्चिंग गाने", "আজকের নোট গোছাও", "இன்றைய குறிப்புகள்"):
            with self.subTest(text=text):
                self.assertEqual(on(text, FRIDAY), 0)
