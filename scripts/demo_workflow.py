"""Run the synthetic customer-to-support workflow locally without Gemini."""
from datetime import datetime, timezone
import json
from pathlib import Path
from uuid import uuid4

from fastapi.testclient import TestClient
from app.config import Settings
from app.main import create_app
from app.seed import DEMO_PASSWORD
from scripts.test_database import isolated_database


def main():
    steps = []
    with isolated_database(False) as url:
        settings = Settings(_env_file=None, app_env='development', engine_mode='demo',
                            database_url=url, seed_demo=True)
        with TestClient(create_app(settings)) as client:
            def sign_in(persona):
                response = client.post('/api/auth/login', json={
                    'email': f'{persona}@demo.omniops', 'password': DEMO_PASSWORD})
                response.raise_for_status()
                return {'Authorization': 'Bearer ' + response.json()['access_token']}

            customer, agent = sign_in('customer'), sign_in('agent')

            def post(path, headers, body):
                response = client.post(path, headers=headers, json=body)
                response.raise_for_status()
                return response.json()

            order = post('/api/chat', customer, {'message': 'Track ORD-1001'})
            assert order['outcome'] == 'answered' and order['citations']
            steps.append('Customer received a cited order status')
            policy = post('/api/chat', customer, {'message': 'What is the return policy?'})
            assert policy['outcome'] == 'answered' and policy['citations']
            steps.append('Customer received a cited return policy')
            handoff = post('/api/chat', customer, {'message': 'I want a human'})
            assert handoff['outcome'] == 'escalated' and handoff['ticket_id']
            ticket = handoff['ticket_id']
            steps.append('Human handoff created a support ticket')
            post(f'/api/tickets/{ticket}/messages', agent, {
                'message': 'Hello, I can help with your request.', 'request_id': str(uuid4())})
            transcript = client.get(f'/api/my-tickets/{ticket}', headers=customer)
            transcript.raise_for_status()
            assert any(m['body'] == 'Hello, I can help with your request.' for m in transcript.json()['messages'])
            steps.append('Customer received the support reply')
            response = client.patch(f'/api/tickets/{ticket}', headers=agent, json={'status': 'resolved'})
            response.raise_for_status()
            detail = client.get(f'/api/my-tickets/{ticket}', headers=customer)
            detail.raise_for_status()
            assert detail.json()['status'] == 'resolved'
            steps.append('Support resolved the ticket')
    result = {'timestamp_utc': datetime.now(timezone.utc).isoformat(), 'engine': 'demo',
              'database': 'temporary SQLite', 'transport': 'in-process TestClient',
              'complete': True, 'steps': steps}
    path = Path('evaluation/demo-workflow.json')
    path.write_text(json.dumps(result, indent=2), encoding='utf-8')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
