"""Kural çözümünü bağımsız doğruluk tablosu ile karşılaştır."""
from itertools import product,combinations
import sys
from pathlib import Path
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"app"))
import kisit


class Constraints(unittest.TestCase):
    def test_truth_tables(self):
        rows=[
            ("A için B gerekir",lambda a,b,c:not a or b),
            ("B aktifse C aktif",lambda a,b,c:not b or c),
            ("A ve C birlikte olamaz",lambda a,b,c:not (a and c)),
            ("B ile C seçeneklerinden tam biri aktif",lambda a,b,c:b!=c),
            ("A ile B seçeneklerinden en az biri aktif",lambda a,b,c:a or b),
            ("A aktif",lambda a,b,c:a),
            ("B pasif",lambda a,b,c:not b),
            ("C açık",lambda a,b,c:c),
            ("C aktifse A pasif",lambda a,b,c:not c or not a),
        ]
        for size in range(2,len(rows)+1):
            for subset in combinations(rows,size):
                lines=[s for s,_ in subset]
                valid=[state for state in product([True,False],repeat=3)
                       if all(rule(*state) for _,rule in subset)]
                got=kisit.consequences(lines)
                self.assertEqual(bool(got),bool(valid),lines)
                if not valid:continue
                for i,name in enumerate("ABC"):
                    if not any(name in s.split() for s in lines):continue
                    values={v[i] for v in valid}
                    expected="belirsiz" if len(values)>1 else ("aktif" if True in values else "pasif")
                    self.assertEqual(got[name],expected,lines)

    def test_unknown_clause_is_not_ignored(self):
        self.assertFalse(kisit.context("A aktif. B için A gerekir. Bugün özel izin var. B açık mı?"))
        self.assertFalse(kisit.context("A aktif. B için A gerekir."))
        self.assertFalse(kisit.context("A aktif. B için A gerekir. "*29+"A?"))

    def test_unicode_and_contradiction(self):
        self.assertIn("İzmir = pasif",kisit.context("İzmir için Çeşme gerekir. Çeşme kapalı. İzmir aktif mi?"))
        self.assertIn("çelişki",kisit.context("İzmir açık. İZMİR pasif. Neden?"))
        self.assertIn("Ege = belirsiz",kisit.context("Ege için Dağ gerekir. Dağ aktif. Ege durumu nedir?"))

    def test_target_only(self):
        self.assertEqual(kisit.context("Akım için Hat gerekir. Hat kapalı. Akım durumu nedir?"),
                         "Kuralların birlikte verdiği sonuç: Akım = pasif")
