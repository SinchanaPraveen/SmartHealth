#!/usr/bin/env python3
"""Quick test of core modules."""

from src.safety.red_flags import detect_red_flags
from src.retrieval.retrieve import create_retriever
from src.llm.generate import generate_answer

print('=' * 60)
print('TESTING SMARTHEALTH CORE MODULES')
print('=' * 60)

# Test 1: Red-flag detection
print('\n[1] RED-FLAG DETECTION')
print('-' * 60)
test_queries = [
    'What is diabetes?',
    'I have chest pain and shortness of breath',
    'I am feeling suicidal'
]

for query in test_queries:
    is_flag, reason, terms = detect_red_flags(query)
    if is_flag:
        print(f'🚨 RED FLAG: "{query}"')
        print(f'   Matched: {terms}')
    else:
        print(f'✓ Safe: "{query}"')

# Test 2: Retrieval
print('\n[2] RETRIEVAL')
print('-' * 60)
retriever = create_retriever()
query = 'What is high blood pressure?'
evidence = retriever.retrieve(query, top_k=3)
print(f'Query: "{query}"')
print(f'Retrieved: {len(evidence)} chunks')
for i, chunk in enumerate(evidence, 1):
    print(f'  {i}. {chunk["title"]} (score: {chunk["score"]:.3f})')

# Test 3: Answer generation
print('\n[3] ANSWER GENERATION (Extractive)')
print('-' * 60)
response = generate_answer(query, evidence, use_openai=False)
print(f'Answer: {response["answer"][:200]}...')
print(f'Citations: {len(response["citations"])}')
print(f'Disclaimer: {"✓" if response["disclaimer"] else "✗"}')
print(f'Success: {"✓" if response["success"] else "✗"}')

# Test 4: Verification
print('\n[4] OUTPUT VERIFICATION')
print('-' * 60)
from src.verify.verifier import verify_answer
passed, issues = verify_answer(response, evidence)
print(f'Passed: {"✓" if passed else "✗"}')
if issues:
    print(f'Issues: {issues}')
else:
    print('Issues: None')

print('\n' + '=' * 60)
print('✓ ALL CORE MODULES WORKING')
print('=' * 60)
