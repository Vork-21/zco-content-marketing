from serpapi import GoogleSearch
import os
from dotenv import load_dotenv

load_dotenv()

print('SERPER_API_KEY present:', bool(os.getenv('SERPER_API_KEY')))
if os.getenv('SERPER_API_KEY'):
    print('Key preview:', os.getenv('SERPER_API_KEY')[:10] + '...')
else:
    print('Key: MISSING')

try:
    search = GoogleSearch({'q': 'test search', 'api_key': os.getenv('SERPER_API_KEY')})
    result = search.get_dict()
    print('API working:', len(result.get('organic_results', [])), 'results found')
    if 'error' in result:
        print('API Error:', result['error'])
except Exception as e:
    print('API Error:', str(e))