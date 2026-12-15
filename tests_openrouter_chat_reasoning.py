"""Regression tests for the free Muse Ember normal-chat policy."""
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock

import tests_isolation  # bind project paths before importing Isaac
from relay import AsyncRelay

class _Response:
    status = 200
    def __init__(self, data): self.data = data
    async def __aenter__(self): return self
    async def __aexit__(self, *_): pass
    async def json(self): return self.data

class _Session:
    def __init__(self, data):
        self.payload = None
        self.data = data
    def post(self, url, **kwargs):
        self.payload = kwargs['json']
        return _Response(self.data)

class OpenRouterNormalChatTests(unittest.IsolatedAsyncioTestCase):
    async def run_call(self, model, normal, data=None):
        relay = object.__new__(AsyncRelay)
        session = _Session(data or {'choices':[{'message':{'content':'Antwort'},'finish_reason':'stop'}],'usage':{'total_tokens':10}})
        relay._get_session = AsyncMock(return_value=session)
        cfg = SimpleNamespace(api_key='synthetic-key',model=model,base_url='https://openrouter.ai/api/v1/chat/completions',extra_headers={},timeout=5)
        kwargs = {'normal_chat':True} if normal else {}
        result = await relay._openrouter(cfg,'TEST_USER_PRIVATE','TEST_SYSTEM_PRIVATE',**kwargs)
        return session.payload, result

    async def test_only_muse_normal_chat_gets_low_reasoning(self):
        id = 'meta/muse-ember-1.1:free'
        self.assertNotIn('reasoning',(await self.run_call(id,False))[0])
        self.assertNotIn('reasoning',(await self.run_call('openrouter/free',True))[0])
        payload, result = await self.run_call(id,True)
        self.assertEqual(payload['reasoning'],{'effort':'low'})
        self.assertEqual(payload['max_tokens'],1200)
        self.assertEqual(result,('Antwort',10))

    async def test_empty_truncated_response_logs_only_safe_metadata(self):
        data={'choices':[{'finish_reason':'length','message':{'content':None,'reasoning':'TEST_REASONING_PRIVATE'}}],
              'usage':{'completion_tokens':800,'completion_tokens_details':{'reasoning_tokens':798},'total_tokens':830}}
        with self.assertLogs('Isaac.Relay',level='WARNING') as logs:
            _, result=await self.run_call('meta/muse-ember-1.1:free',False,data)
        self.assertEqual(result,(None,830))
        line=' '.join(logs.output)
        self.assertIn('finish_reason=length',line)
        self.assertIn('reasoning_tokens=798',line)
        self.assertNotIn('PRIVATE',line)
        self.assertNotIn('synthetic-key',line)
