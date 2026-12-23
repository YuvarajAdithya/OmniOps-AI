"""Private reply previews. Only the existing send endpoint writes messages."""
from .agents import Context, respond
from .languages import HANDOFF_REQUESTS, NAMES, customer_language


HANDOFF_ONLY = {text.casefold().rstrip(".।!?") for text in HANDOFF_REQUESTS.values()} | {
    "human", "a human please", "i want a human", "can i speak to a human", "talk to a person",
    "மனித உதவி வேண்டும்", "मुझे इंसान से बात करनी है", "మానవ సహాయం కావాలి",
    "mujhe support specialist chahiye", "mujhe insaan se baat karni hai",
}


CLARIFY = {
    "ta-en": "Contact pannadhukku nandri. Enna help venum nu konjam details sollunga.",
    "te-en": "Contact chesinanduku thanks. Meeku em help kavalo konchem details cheppandi.",
    "en": "Thanks for reaching out. Could you share a few more details about what you need help with?",
    "ta": "தொடர்பு கொண்டதற்கு நன்றி. உங்களுக்கு என்ன உதவி தேவை என்பதை இன்னும் கொஞ்சம் விளக்க முடியுமா?",
    "hi": "संपर्क करने के लिए धन्यवाद। कृपया थोड़ा और बताइए कि आपको किस विषय में मदद चाहिए।",
    "te": "మమ్మల్ని సంప్రదించినందుకు ధన్యవాదాలు. మీకు ఏ విషయంలో సహాయం కావాలో మరికొన్ని వివరాలు చెప్పగలరా?",
    "hi-en": "Contact karne ke liye shukriya. Aapko kis cheez mein help chahiye? Thodi aur details bata sakte hain?",
}

VERIFY_ORDER = {
    "ta-en": "Unga account-la indha order-a verify panna mudiyala. Receipt-la irukkura order number-a confirm pannunga.",
    "te-en": "Mee account lo ee order verify kaaledu. Receipt lo unna order number confirm cheyandi.",
    "en": "I couldn't verify that order on your account. Could you confirm the order number on your receipt?",
    "ta": "உங்கள் கணக்கில் அந்த ஆர்டரை உறுதிப்படுத்த முடியவில்லை. ரசீதில் உள்ள ஆர்டர் எண்ணைச் சரிபார்த்துச் சொல்ல முடியுமா?",
    "hi": "आपके खाते में इस ऑर्डर की पुष्टि नहीं हो सकी। कृपया रसीद पर लिखा ऑर्डर नंबर जाँचकर बताइए।",
    "te": "మీ ఖాతాలో ఆ ఆర్డర్‌ను నిర్ధారించలేకపోయాను. దయచేసి రసీదులో ఉన్న ఆర్డర్ నంబర్‌ను సరిచూసి చెప్పగలరా?",
    "hi-en": "Aapke account mein yeh order verify nahi ho paaya. Receipt par jo order number hai, use confirm kar sakte hain?",
}


# Draft a support reply from the latest question and available sources.
def draft_reply(db, settings, embedder, owner, ticket, rows, language):
    questions = [row for row in rows if row.role == "user"]
    if language == "auto":
        language = customer_language(ticket, rows)

    # The UI's handoff request carries no business question of its own.
    while questions and questions[-1].body.strip().casefold().rstrip(".।!?") in HANDOFF_ONLY:
        questions.pop()
    draft = {"language": language, "language_name": NAMES[language], "engine": "template",
             "text": CLARIFY[language], "citations": [], "last_message_id": rows[-1].id if rows else None}
    if not questions:
        return draft

    # Use the latest customer question as the draft request.
    question = questions.pop()
    history = [{"role": "user", "body": row.body} for row in questions[-8:]]
    ctx = Context(db, owner, embedder, language, drafting=True)
    result = respond(ctx, settings, question.body, history)
    if result["escalation_reason"] == "Unable to verify an accessible order":
        draft["text"] = VERIFY_ORDER[language]
    if not result["citations"]:
        return draft
    text = result["answer"]
    for source in result["citations"]:
        text = text.replace("[" + source["id"] + "]", "")
    text = text.strip()
    if text and len(text) <= 4000:
        draft.update(text=text, citations=result["citations"], engine=result["engine"])
    return draft
