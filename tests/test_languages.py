import pytest


@pytest.mark.parametrize('language,query,packaging', [
    ('ta', 'பொருளை திருப்பி அனுப்ப எத்தனை நாட்கள் உள்ளன?', 'அசல் பேக்கிங்கில்'),
    ('ta-en', 'Return panna ethana days irukku?', 'Original packaging-la'),
    ('te-en', 'Return cheyadaniki enni days unnayi?', 'Original packaging lo'),
])
def test_return_answer_includes_packaging(client, customer, language, query, packaging):
    response = client.post('/api/chat', headers=customer, json={'message': query, 'language': language})
    assert response.status_code == 200
    answer = response.json()
    assert answer['outcome'] == 'answered'
    assert packaging in answer['answer']


@pytest.mark.parametrize('language,query,expected', [
    ('ta-en', 'Standard delivery-ku evlo time aagum?', 'INR 999'),
    ('te-en', 'Standard delivery ki enni days padutundi?', 'INR 999'),
    ('ta', 'உத்தரவாதம் எத்தனை மாதங்கள்?', 'சாதாரண தேய்மானம்'),
    ('ta-en', 'Warranty ethana maasam?', 'normal wear'),
    ('te-en', 'Warranty enni nelalu?', 'normal wear'),
    ('hi-en', 'Warranty kitne mahine ki hai?', 'normal wear'),
])
def test_policy_answers_include_reviewed_details(client, customer, language, query, expected):
    response = client.post('/api/chat', headers=customer, json={'message': query, 'language': language})
    assert response.status_code == 200
    assert response.json()['outcome'] == 'answered'
    assert expected in response.json()['answer']


@pytest.mark.parametrize("language,greeting,track,status,policy,fact,handoff,queued", [
    ("en","Hello","Track my order","In transit","Warranty period?","12-month","A human please","specialist"),
    ("ta","வணக்கம்","எனது ஆர்டர் எங்கே?","வழியில்","உத்தரவாதம் எத்தனை மாதங்கள்?","12 மாத","மனித உதவி வேண்டும்","உதவி நிபுணருக்கு"),
    ("hi","नमस्ते","मेरा ऑर्डर कहाँ है?","रास्ते में","वारंटी कितने महीने की है?","12 महीने","सहायता टीम से बात करनी है","सहायता टीम"),
    ("te","నమస్కారం","నా ఆర్డర్ ఎక్కడ ఉంది?","రవాణాలో","వారంటీ ఎంతకాలం ఉంటుంది?","12 నెలల","సహాయ బృందంతో మాట్లాడాలి","సహాయ బృందానికి"),
    ("hi-en","Namaste","Mera order kahan hai?","Abhi status","Warranty kitne mahine ki hai?","12 mahine","Mujhe insaan se baat karni hai","support specialist"),
    ("ta-en","Vanakkam","En order enga irukku?","Unga order","Warranty ethana maasam?","12 maasam","Enakku support agent kitta pesanum.","support team-kku"),
    ("te-en","Namaskaram","Naa order ekkada undi?","Mee order","Warranty enni nelalu?","12 nelalu","Naaku support agent tho matladali.","support team ki"),
])
def test_customer_journey(client, customer, admin, language, greeting, track, status, policy, fact, handoff, queued):
    conversation = None

    def ask(message):
        nonlocal conversation
        response = client.post("/api/chat", headers=customer, json={"message": message, "conversation_id": conversation})
        assert response.status_code == 200
        result = response.json()
        assert result["language"] == language
        conversation = result["conversation_id"]
        return result

    assert ask(greeting)["outcome"] == "answered"
    assert ask(track)["route"] == "orders"
    order = ask("ORD-1001")
    assert status in order["answer"]
    assert order["citations"][0]["source_id"] == "order:ORD-1001"
    answer = ask(policy)
    assert fact in answer["answer"] and fact in answer["citations"][0]["excerpt"]
    ticket = ask(handoff)
    assert queued in ticket["answer"] and ticket["ticket_id"]
    assert client.get("/api/tickets", headers=admin).json()[0]["language"] == language
    assert client.get("/api/metrics", headers=admin).json()["languages"][language] == 5


def test_language_override_switch_and_document_import(client, customer, admin):
    def chat(text, language="auto", cid=None):
        return client.post("/api/chat", headers=customer,
                           json={"message":text,"language":language,"conversation_id":cid}).json()
    first = chat("Track my order", "hi")
    assert "ऑर्डर नंबर" in first["answer"]
    second = chat("ORD-1002", cid=first["conversation_id"])
    assert "तैयार" in second["answer"]
    third = chat("Where is it?", cid=first["conversation_id"])
    assert third["language"] == "en" and "Processing" in third["answer"]
    response = client.post("/api/knowledge",headers=admin,json={"source_id":"te-pickup","title":"పికప్",
        "text":"పికప్ కౌంటర్ మధ్యాహ్నం మూడు గంటలకు మూసివేస్తారు.","language":"te","synthetic":True})
    assert response.status_code == 201
    result = chat("పికప్ కౌంటర్ ఎప్పుడు మూసివేస్తారు?")
    assert result["citations"][0]["source_id"] == "te-pickup"
