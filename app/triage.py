"""Rules for reported incidents, shared by chat and human support."""
import re
import unicodedata
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from .db import Message, Ticket, TicketPriority


LEVELS = ("standard", "high", "urgent")


@dataclass(frozen=True)
class Priority:
    rank: int
    reason: str


# The highest matching incident wins, including when a customer reports two problems.
RULES = (
    (Priority(2, "Customer reported an unauthorized payment"), (
        "unauthorized charge", "unauthorised charge", "unauthorized transaction", "unauthorised transaction",
        "payment i didn't make", "charged without my permission", "unauthorized payment", "unauthorised payment",
        "i didn't authorize this charge", "i did not authorize this payment", "i don't recognize this charge",
        "என் அனுமதி இல்லாமல் பணம்", "நான் செய்யாத பரிவர்த்தனை", "मेरी अनुमति के बिना पैसे",
        "अनधिकृत लेनदेन", "నా అనుమతి లేకుండా డబ్బు", "నేను చేయని లావాదేవీ",
        "bina permission paise", "maine payment nahi kiya", "en permission illama amount",
        "naan payment pannala", "naa permission lekunda amount", "nenu payment cheyaledu",
    )),
    (Priority(2, "Customer reported a duplicate charge"), (
        "charged twice", "charged me twice", "double charged", "charged double", "charged me double",
        "debited twice", "deducted twice", "paid twice", "duplicate charge", "duplicate payment",
        "double debit", "double payment", "double charge", "twice deducted", "billed twice", "charged two times",
        "இரண்டு முறை பணம்", "இருமுறை பணம்", "பணம் இரண்டு முறை", "பணம் இருமுறை", "ரெண்டு தடவை பணம்",
        "दो बार पैसे कट", "पैसे दो बार कट", "दो बार भुगतान", "दो बार पैसा कट", "दो बार चार्ज",
        "రెండుసార్లు డబ్బు", "రెండు సార్లు డబ్బు", "డబ్బు రెండుసార్లు", "డబ్బులు రెండు సార్లు",
        "do baar paise", "do bar paise", "paise do baar", "do baar payment", "do baar charge",
        "rendu vaati amount", "rendu vati amount", "rendu thadava amount", "rendu murai panam",
        "rendu sarlu amount", "rendu saarlu amount", "rendu sarlu dabbu", "amount rendu sarlu", "amount rendu vaati",
        "amount rendu saarlu", "rendu vaati payment", "rendu sarlu payment", "payment rendu sarlu",
    )),
    (Priority(1, "Customer reported a missing delivery"), (
        "delivered but not received", "delivered but i didn't receive", "delivered but never received",
        "delivered but i haven't received", "never received my order", "my order never arrived",
        "i didn't receive my order", "i haven't received my order", "my order is missing", "order not delivered",
        "delivered but i never received", "my order is still missing", "package never arrived",
        "my parcel is missing", "package is missing", "order hasn't arrived", "order has not arrived",
        "ஆர்டர் வரவில்லை", "பொருள் கிடைக்கவில்லை", "டெலிவரி ஆகவில்லை", "ऑर्डर नहीं मिला",
        "ऑर्डर अभी तक नहीं आया", "सामान नहीं मिला", "ఆర్డర్ రాలేదు", "పార్సెల్ రాలేదు",
        "order nahi mila", "order nahi aaya", "parcel nahi mila", "order varala", "order varavillai",
        "parcel varala", "order raledu", "order raaledu", "parcel raledu", "parcel raaledu",
    )),
    (Priority(1, "Customer reported a damaged item"), (
        "arrived damaged", "arrived broken", "received a damaged", "received a broken", "item is broken",
        "product is damaged", "my item is damaged", "my order is damaged", "was damaged on arrival",
        "my package arrived broken", "received damaged", "received broken", "came broken", "came damaged",
        "உடைந்து வந்த", "சேதமாக வந்த", "சேதமடைந்து வந்த", "टूटा हुआ मिला", "टूटा हुआ आया",
        "क्षतिग्रस्त मिला", "పగిలి వచ్చింది", "పాడై వచ్చింది", "విరిగిపోయింది",
        "toota hua", "tuta hua", "damaged aaya", "damage aaya", "damage aagi", "damage ah vandhuchu",
        "odanju vandhuchu", "udainthu vanthathu", "damage ayindi", "damage ayyindi", "pagili vachindi",
    )),
    (Priority(1, "Customer requested a formal complaint review"), (
        "file a complaint", "raise a complaint", "lodge a complaint", "make a formal complaint",
        "புகார் அளிக்க வேண்டும்", "புகார் செய்ய வேண்டும்", "शिकायत दर्ज करनी है",
        "ఫిర్యాదు చేయాలి", "complaint karni hai", "complaint pannanum", "complaint cheyali",
    )),
)

# Some Indic phrases end in a stem to allow inflection.
PATTERNS = [
    (priority, re.compile(r"(?<!\w)(?:" + "|".join(map(re.escape, phrases)) + r")(?![a-z])"))
    for priority, phrases in RULES
]
EXCLUSION = re.compile(
    r"\b(?:what if|if i|if an|if my|hypothetically|how to prevent|policy for|policy on|what is a|"
    r"wasn't|was not|was never|not a|not been|not actually|never been|haven't been|isn't|is not|"
    r"not charged|not double|not damaged|not broken|didn't get charged|don't want to file|"
    r"do not want to file|how do i avoid|avoid being|what happens if)\b"
    r"|(?:என்றால்|अगर |यदि |ఒకవేళ|అయితే|\bagar\b|\birundha\b|\bayithe\b)"
)


# Match incident phrases to a support priority.
def classify(text):
    text = unicodedata.normalize("NFC", text).casefold().replace("’", "'")
    text = re.sub(r"\bord-\d+\b", " ", text)
    text = re.sub(r"[-,\s]+", " ", text)
    clauses = re.split(r"[.!?;।]|\b(?:but i was|however|instead)\b", text)
    # Check higher-priority patterns first across the message clauses.
    for priority, pattern in PATTERNS:
        for clause in clauses:
            if pattern.search(clause) and not EXCLUSION.search(clause):
                return priority
    return None


# Save the priority and promote it when a new message needs faster attention.
def record_priority(db, ticket_id, priority, message_id=None):
    """Customer follow-ups can promote a ticket. Only staff can lower its rank."""
    insert = pg_insert if db.get_bind().dialect.name == "postgresql" else sqlite_insert
    values = {"rank": priority.rank, "reason": priority.reason, "message_id": message_id}
    statement = insert(TicketPriority).values(ticket_id=ticket_id, **values)
    db.execute(statement.on_conflict_do_update(
        index_elements=[TicketPriority.ticket_id], set_=values,
        where=TicketPriority.rank < priority.rank if message_id else None,
    ))


# Prepare priority details for the support screen.
def priority_fields(row):
    return {"priority": LEVELS[row.rank] if row else "standard",
            "priority_reason": row.reason if row else None,
            "priority_message_id": row.message_id if row else None}


# Fill in priorities for older open requests that have none.
def initialize_priorities(db):
    """Classify open requests from older versions once, preserving staff decisions."""
    missing = (select(Ticket.id, Message.id, Message.body)
               .join_from(Ticket, Message, Message.conversation_id == Ticket.conversation_id)
               .outerjoin(TicketPriority, TicketPriority.ticket_id == Ticket.id)
               .where(Ticket.status == "open", TicketPriority.ticket_id.is_(None), Message.role == "user")
               .order_by(Ticket.id, Message.created_at))
    priorities = {}
    for tid, mid, body in db.execute(missing):
        current = priorities.setdefault(tid, {"ticket_id": tid, "rank": 0, "reason": "Routine support request",
                                             "message_id": None})
        incident = classify(body)
        if incident and incident.rank > current["rank"]:
            current.update(rank=incident.rank, reason=incident.reason, message_id=mid)
    if priorities:
        insert = pg_insert if db.get_bind().dialect.name == "postgresql" else sqlite_insert
        db.execute(insert(TicketPriority.__table__).on_conflict_do_nothing(), list(priorities.values()))
        db.commit()
