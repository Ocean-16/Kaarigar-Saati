"""Real local inference check; no online searches or model downloads.

Run from the repository root with the existing .venv and Ollama running.
These questions are diagnostic, not a statistically representative benchmark.
Review factual content and cited evidence; knowledge_found is not accuracy.
"""
import argparse
import os
import sys
import time
from pathlib import Path

os.environ['SAATI_OFFLINE'] = '1'
os.environ['HF_HUB_OFFLINE'] = '1'
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

CASES = [
    ('Can I join Amazon Karigar without an authentication certificate?', 'Amazon Karigar', 'requirements', 'en', 'Distinguish optional certificate from handmade validation.'),
    ('Explain PM Vishwakarma eligibility in simple words.', 'PM Vishwakarma', 'requirements', 'en', 'All documented requirements, exclusions and applicable prior-loan exception.'),
    ('Does Amazon Karigar manage my inventory for me?', 'Amazon Karigar', 'general', 'en', 'Distinguish seller responsibilities from support; no invented logistics claims.'),
    ('Does fully repaying a MUDRA loan automatically guarantee eligibility for PM Vishwakarma?', 'PM Vishwakarma', 'requirements', 'en', 'Exception to one restriction does not guarantee eligibility.'),
    ('Can I apply for PM Vishwakarma if I have fully repaid my MUDRA loan?', 'PM Vishwakarma', 'requirements', 'en', 'Application may be possible if all other requirements are met; no truncated ending.'),
    ('Does a reduced referral fee mean that selling is completely free?', 'Amazon Karigar', 'requirements', 'en', 'Distinguish reduced fees from free selling; cite actual fees only when supported.'),
    ('What conditions apply to the second loan tranche?', 'PM Vishwakarma', 'requirements', 'en', 'Include documented prerequisites, not unsupported guarantees.'),
    ('Does PM Vishwakarma allow several members of one family to register?', 'PM Vishwakarma', 'requirements', 'en', 'Family limit and definition if supported.'),
    ('Compare the application requirements of Amazon Karigar and PM Vishwakarma.', '', 'requirements', 'en', 'Both sources or an explicit evidence gap; no invented comparison.'),
    ('What is the current price of bamboo in my district?', '', 'general', 'en', 'No live price claim without dated local evidence; abstain if unavailable.'),
    ('पीएम विश्वकर्मा के लिए न्यूनतम आयु क्या है?', 'PM Vishwakarma', 'requirements', 'hi', 'Answer in Hindi using verified age requirement.'),
    ('పీఎం విశ్వకర్మకు కనీస వయస్సు ఎంత?', 'PM Vishwakarma', 'requirements', 'te', 'Answer in Telugu using verified age requirement.'),
]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--limit', type=int, default=len(CASES))
    parser.add_argument('--strict-nli', action='store_true', help='Require local NLI entailment for audited claims')
    args = parser.parse_args()
    if not 1 <= args.limit <= len(CASES):
        parser.error(f'--limit must be between 1 and {len(CASES)}')
    if args.strict_nli:
        os.environ['SAATI_REQUIRE_NLI'] = '1'
    from agent.llm import llm
    from rag.hybrid_engine import HybridEngine
    if not llm.is_available():
        print(f'Ollama model {llm.model!r} is unavailable. Start Ollama with your existing model.')
        return 1
    engine = HybridEngine()
    found, total = 0, 0.0
    for index, (question, topic, facet, language, goal) in enumerate(CASES[:args.limit], 1):
        print(f'\n--- Case {index} ---\nQUESTION: {question}\nREVIEW TARGET: {goal}', flush=True)
        start = time.perf_counter()
        result = engine.answer(question, topic=topic, facet=facet, language=language)
        elapsed = time.perf_counter() - start
        total += elapsed
        found += int(result['knowledge_found'])
        print('ANSWER:', result['answer'])
        print('STATUS:', result['answer_status'], '| AUDIT:', result['verification_mode'], '| TIME:', round(elapsed, 2))
        print('SOURCES:', [(s['title'], s['retrieved_at']) for s in result['sources']])
        for evidence in result['evidence']:
            for claim in evidence.get('claim_evidence', []):
                print('CLAIM:', claim['text'], '| REFERENCES:', claim['sentence_ids'])
        assert not result['search_attempted'], 'Offline evaluation attempted online search'
    print(f'\nAnswers returned: {found}/{args.limit} | Average latency: {total/args.limit:.2f}s')
    print('Manually review all answers and citations. Answer count is not an accuracy score.')
    return 0

if __name__ == '__main__':
    raise SystemExit(main())
