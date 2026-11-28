import unittest
from resolution_intel.templates import (
    _char_ngrams,
    _jaccard,
    _simhash,
    _tokens,
    detect_near_templates,
)


class TemplatesTests(unittest.TestCase):
    def test_char_ngrams_extracts_trigrams(self):
        grams = _char_ngrams("hello")
        self.assertEqual(grams, {"hel", "ell", "llo"})

    def test_tokens_extracts_words(self):
        tokens = _tokens("The inspector visited, and repaired!")
        self.assertEqual(tokens, {"the", "inspector", "visited", "and", "repaired"})

    def test_jaccard_identical_and_disjoint(self):
        self.assertEqual(_jaccard({"a", "b"}, {"a", "b"}), 1.0)
        self.assertEqual(_jaccard({"a"}, {"b"}), 0.0)
        self.assertEqual(_jaccard(set(), set()), 1.0)

    def test_simhash_deterministic(self):
        ngrams1 = _char_ngrams("The Department of Transportation repaired the pothole.")
        ngrams2 = _char_ngrams("The Department of Transportation repaired the pothole.")
        h1 = _simhash(ngrams1)
        h2 = _simhash(ngrams2)
        self.assertEqual(h1, h2)
        ngrams3 = _char_ngrams("Completely different complaint about noisy animals at night.")
        h3 = _simhash(ngrams3)
        self.assertNotEqual(h1, h3)

    def test_detect_near_templates_empty(self):
        res = detect_near_templates({})
        self.assertEqual(res["pairs"], [])
        self.assertEqual(res["groups"], [])
        self.assertEqual(res["candidate_count"], 0)

    def test_detect_near_templates_grouping(self):
        texts = {
            "t1": "The inspector visited the property and issued a violation.",
            "t2": "The inspector visited the property and issued violation.",
            "t3": "Unrelated garbage collection notice for next week.",
        }
        res = detect_near_templates(texts, char_threshold=0.8, token_threshold=0.7)
        self.assertEqual(len(res["groups"]), 1)
        self.assertEqual(set(res["groups"][0]["member_text_ids"]), {"t1", "t2"})
