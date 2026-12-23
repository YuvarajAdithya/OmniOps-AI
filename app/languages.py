"""Supported customer reply languages and conservative script detection."""
import re
from typing import Literal, get_args

Language = Literal["en", "ta", "hi", "te", "hi-en", "ta-en", "te-en"]
LANGUAGES = get_args(Language)
HANDOFF_REQUESTS = {
    "en": "Please connect me with a human support specialist.",
    "ta": "உதவி நிபுணருடன் பேச விரும்புகிறேன்.",
    "hi": "मुझे सहायता टीम से बात करनी है।",
    "te": "నాకు సహాయ బృందంతో మాట్లాడాలి.",
    "hi-en": "Mujhe support specialist se baat karni hai.",
    "ta-en": "Enakku support agent kitta pesanum.",
    "te-en": "Naaku support agent tho matladali.",
}
NAMES = {"en": "English", "ta": "Tamil", "hi": "Hindi in Devanagari",
         "te": "Telugu", "hi-en": "Roman-script Hinglish",
         "ta-en": "Tanglish (Roman-script Tamil and English)",
         "te-en": "Tenglish (Roman-script Telugu and English)"}
SCRIPTS = {"ta": r"[\u0b80-\u0bff]", "hi": r"[\u0900-\u097f]", "te": r"[\u0c00-\u0c7f]"}


MIXED_WORDS = {
    "ta-en": set((
        "vanakkam en enoda ennoda enakku enna enga enge irukku iruku irukka iruka eppo eppadi epdi "
        "varum varuma vandhuchu sollunga sollu pannunga pannanum panrathu pannalaam pannalam aagum "
        "aachu aaguma venum vendum evlo ethana ethanai naal naatkal maasam maadhangal kitta pesanum "
        "nandri illa kedakkuma kidaikkuma anuppunga unga irukkinrathu mudiyuma pannu vaati thadava varala "
        "odanju aagi panam vandhuchu varavillai"
    ).split()),
    "te-en": set((
        "namaskaram naa naaku naku naadi ekkada undi undhi unda eppudu epudu ela vastundi vasthundi "
        "vastundhi vasthundhi kavali kaavali cheyali cheyyali cheyandi cheyyandi cheyochu cheppandi "
        "cheppu enni entha rojulu rojullo nelalu matladali maatladali ledu ledhu dhanyavadalu pampandi "
        "padutundi avuthundi avutundi ivvandi vachindi vachindhi enti cheyyi cheyi chesanu "
        "sarlu saarlu dabbu raledu raaledu ayindi ayyindi pagili"
    ).split()),
    "hi-en": set("mera meri hai hain kya kaise chahiye kab mujhe nahi namaste kitne wapas karo kahan batao hoga paise baar hua".split()),
}


# Detect native scripts and mixed-language words, keeping the previous language for short replies.
def detect_language(text, previous="en"):
    # Check native scripts before looking for mixed-language words.
    for language, pattern in SCRIPTS.items():
        if re.search(pattern, text):
            return language
    # Look for common words used in mixed-language messages.
    words = set(re.findall(r"[a-z]+", text.casefold()))
    for language, markers in MIXED_WORDS.items():
        if words & markers:
            return language
    if re.search(r"\bna (order|refund|delivery|parcel)\b", text.casefold()):
        return "te-en"
    # Identifiers, numbers and short acknowledgements carry no new language signal.
    remainder = re.sub(r"\bORD-\d+\b", "", text, flags=re.I).strip(" .!?").lower()
    if not re.search(r"[a-z]", remainder) or remainder in {"ok", "okay"}:
        return previous if previous in LANGUAGES else "en"
    return "en"


# Track the latest customer language across the conversation.
def customer_language(ticket, rows):
    language = ticket.language
    for row in rows:
        if row.role == "assistant":
            language = row.details.get("language", language)
        elif row.role == "user" and row.details.get("channel") == "human_support":
            language = detect_language(row.body, language)
    return language
