"""File photos of Kerala, matched to a story by topic. All from Wikimedia Commons under free licences."""
import re
from typing import NamedTuple
from urllib.parse import quote


class Photo(NamedTuple):
    key: str
    words: str  # regex of English words that point to this topic
    caption: str
    title: str  # file name on Wikimedia Commons
    author: str
    licence: str

    @property
    def large(self) -> str:
        return f"/static/img/photos/{self.key}.jpg?v=1"

    @property
    def small(self) -> str:
        return f"/static/img/photos/{self.key}-s.webp?v=1"

    @property
    def page(self) -> str:
        return "https://commons.wikimedia.org/wiki/File:" + quote(self.title.replace(" ", "_"))

    @property
    def licence_url(self) -> str:
        if self.licence == "CC0":
            return "https://creativecommons.org/publicdomain/zero/1.0/"
        kind, version = self.licence.removeprefix("CC ").split()
        return f"https://creativecommons.org/licenses/{kind.lower()}/{version}/"


# Specific topics first: on a tie the earlier one wins, and "government" matches almost every story
PHOTOS = [
    Photo("farm", r"paddy|rice|ration|farm\w*|crops?|agricultur\w*|coconuts?|rubber|harvest", "کیرالہ میں دھان کا کھیت", "Paddy field in Kerala.jpg", "Shagil Kannur", "CC BY-SA 4.0"),
    Photo("court", r"courts?|judges?|verdict|bail|petitions?|plea|tribunal", "کیرالہ ہائی کورٹ، کوچی", "Kerala High Court building in Ernakulam 03.jpg", "Pinakpani", "CC BY 4.0"),
    Photo("river", r"rivers?|drown\w*|dams?|flood\w*|reservoir|mullaperiyar", "منجالی، کیرالہ", "Manjaly 01.jpg", "Krishnadasekm", "CC BY-SA 3.0"),
    Photo("police", r"police|arrest\w*|adgp|dgp|crimes?|murder\w*|stabb\w*|theft|fraud|custody|fir|vigilance|narcotics|mdma|ganja", "کوچی میں کیرالہ پولیس کی گاڑی", "KeralaPolice@Kochi.jpg", "Captain", "CC BY-SA 3.0"),
    Photo("education", r"school\w*|students?|universit\w*|colleges?|education|exams?|teachers?|syllabus|sslc", "یونیورسٹی آف کیرالہ، تھرواننت پورم", "University of Kerala.jpg", "Sanu N", "CC BY-SA 4.0"),
    Photo("health", r"hospitals?|health|doctors?|disease|virus|nipah|fever|patients?|medical|nurses?|vaccin\w*", "ضلع ہسپتال، کانہن گاڈ", "District hospital Kanhangad (27738).jpg", "Ajeeshkumar4u", "CC BY-SA 4.0"),
    Photo("port", r"ports?|maritime|ships?|vessels?|cargo|containers?|vizhinjam|shipping|shipyard|harbour", "کوچی کی بندرگاہ", "Cochin Port in Kerala 002.jpg", "Tarunsamanta", "CC BY-SA 4.0"),
    Photo("fishing", r"fisher\w*|fishing|fish|trawl\w*|coast\w*|sea|beach\w*", "کیرالہ میں مچھلی پکڑنے کا جال", "Missahita02.jpg", "Missahita Haania", "CC BY-SA 4.0"),
    Photo("weather", r"rains?|rainfall|monsoon|landslid\w*|cyclone|storm|imd|weather|heatwave|forests?|tribal", "اڈوکی کی پہاڑیاں", "Idukki11452.jpg", "Abhinavpn17", "CC BY-SA 4.0"),
    Photo("wildlife", r"elephants?|tigers?|leopards?|wildlife|animals?|boars?", "پنّتور کوٹہ کا ایک ہاتھی", "Elephant at Punnathur kotta.jpg", "Saisundar.s", "CC BY-SA 4.0"),
    Photo("bus", r"ksrtc|bus|buses|roads?|accidents?|highways?|traffic|vehicles?|motor", "کیرالہ کی سرکاری بس", "Ksrtc super fast bus.jpg", "Thilsebatti", "CC0"),
    Photo("metro", r"metro|rail|railways?|trains?", "کوچی میٹرو", "Beautiful Kochi Metro Train.jpg", "Arisepeter", "CC BY-SA 4.0"),
    Photo("airport", r"airports?|flights?|airlines?|aviation|gulf|expatriates?|nris?|pravasi", "کوچی بین الاقوامی ہوائی اڈہ", "Cochin International Airport IMG 20251109 114917159.jpg", "Ranjithsiji", "CC BY-SA 4.0"),
    Photo("tea", r"tourism|tourists?|munnar|tea|plantations?|resorts?", "منار میں چائے کے باغات", "Munnar tea garden Nov-2026 2.jpg", "Joydeep Chakraborty", "CC BY-SA 4.0"),
    Photo("politics", r"assembly|cpm|cpi|congress|bjp|udf|ldf|mlas?|elections?|electoral|party|opposition|polls?|voters?|governor", "کیرالہ قانون ساز اسمبلی، تھرواننت پورم", "Kerala State Legislative Assembly building, Trivandrum - sautvmcc2k26 (12).jpg", "Vinayaraj", "CC BY-SA 4.0"),
    Photo("government", r"government|cabinet|ministers?|secretary|secretariat|budget|pensions?|welfare|schemes?|panchayats?|local body|honorari\w*|municipal\w*|corporation", "کیرالہ سیکریٹریٹ، تھرواننت پورم", "Government Secretariat of Kerala 001.jpg", "Shagil Kannur", "CC BY-SA 4.0"),
]
OTHER = Photo("kerala", "", "نیڈوموڈی کے آبی راستے، کیرالہ", "Nedumudy - Houseboat.jpg", "Ingo Mehling", "CC BY-SA 4.0")


def photo_for(article) -> Photo | None:
    """The photo for a Kerala story. The address comes from the English headline, so a word there counts three times."""
    if article.category != "KERALA":
        return None

    def score(p: Photo) -> int:
        hits = lambda text: len(re.findall(rf"\b(?:{p.words})\b", text, re.I))
        return 3 * hits(article.slug.replace("-", " ")) + hits(article.english_summary or "")

    best = max(PHOTOS, key=score)
    return best if score(best) else OTHER


def photos_for(articles) -> dict[str, Photo]:
    """One photo per story on a page, by slug. A repeated picture looks like a mistake, so only the first story keeps it."""
    chosen: dict[str, Photo] = {}
    for a in articles:
        photo = photo_for(a)
        if photo and photo not in chosen.values():
            chosen[a.slug] = photo
    return chosen
