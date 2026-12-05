"""
Unit tests for the Indian Legal Precedent Graph (precedent_graph.py).
"""

import unittest

from precedent_graph import build_precedent_graph, classify_citation_treatment


class TestPrecedentGraph(unittest.TestCase):
    def test_treatment_classification(self):
        self.assertEqual(classify_citation_treatment("We followed the ratio in State v. Sharma."), "FOLLOWED")
        self.assertEqual(classify_citation_treatment("The decision in Rao v. Verma is distinguished on facts."), "DISTINGUISHED")
        self.assertEqual(classify_citation_treatment("The High Court order in Das v. Roy is reversed."), "REVERSED")
        self.assertEqual(classify_citation_treatment("The earlier view in Khan v. Union stands overruled."), "OVERRULED")
        self.assertEqual(classify_citation_treatment("Referred to Mehta v. State."), "CITED")

    def test_build_precedent_graph(self):
        docs = [
            {
                "doc_id": "J1",
                "case_title": "Alpha v. Beta",
                "court": "Supreme Court of India",
                "year": 2023,
                "passages": [
                    {"page": 2, "text": "We followed the ratio in State of Punjab v. Singh."},
                    {"page": 5, "text": "The earlier ruling in ABC v. XYZ stands overruled."},
                    {"page": 7, "text": "The decision in Rao v. Verma is distinguished."},
                ],
            }
        ]
        g = build_precedent_graph(docs)
        self.assertEqual(g["summary"]["total_edges"], 3)
        rels = {e["relationship"] for e in g["edges"]}
        self.assertEqual(rels, {"FOLLOWED", "OVERRULED", "DISTINGUISHED"})


if __name__ == "__main__":
    unittest.main()
