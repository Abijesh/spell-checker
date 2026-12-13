import unittest, sys
from pathlib import Path
from types import SimpleNamespace as N
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from core import Word, check_lines

class FakeLinter:
    def __init__(self, *lints): self.lints = lints
    def lint(self, text, **kwargs): return self.lints

def lint(a,b,kind='Spelling',suggestion='experience'):
    return N(span=N(start=a,end=b), lint_kind=kind, message='Check this', suggestions=[N(kind='replace',replacement_text=suggestion)])

class MappingTest(unittest.TestCase):
    def setUp(self):
        self.words = [Word('Better', 10,20,50,15), Word('experiance', 65,20,90,15)]
    def test_spelling(self):
        result = check_lines([self.words],FakeLinter(lint(7,17)))
        self.assertEqual(result[0].text,'experiance')
        self.assertEqual(result[0].boxes,((65,20,90,15),))
        self.assertEqual(result[0].suggestion,'experience')
    def test_multiword(self):
        result = check_lines([self.words],FakeLinter(lint(0,17,'Grammar')))
        self.assertEqual(len(result[0].boxes),2)
        self.assertEqual(result[0].kind,'grammar')
    def test_ignore(self):
        self.assertEqual(check_lines([self.words],FakeLinter(lint(7,17)),['Experiance']),[])
    def test_invalid_span(self):
        self.assertEqual(check_lines([self.words],FakeLinter(lint(7,70))),[])
    def test_filter_style(self):
        self.assertEqual(check_lines([self.words],FakeLinter(lint(7,17,'Style'))),[])
    def test_asset_name_does_not_hide_nearby_typo(self):
        for asset in ('Hero_V2', 'brandAssets', 'media/logo.svg', 'XPHER'):
            with self.subTest(asset=asset):
                words = [Word(asset,0,0,50,15), self.words[1]]
                offset = len(asset) + 1
                linter = FakeLinter(lint(0,len(asset)), lint(offset,offset+10))
                self.assertEqual([i.text for i in check_lines([words],linter)], ['experiance'])

    def test_insert_after_copies_the_complete_replacement(self):
        from enum import IntEnum
        class Kind(IntEnum):
            INSERT_AFTER = 2
        item = lint(0,6,'Grammar',',')
        item.suggestions[0].kind = Kind.INSERT_AFTER
        self.assertEqual(check_lines([self.words],FakeLinter(item))[0].suggestion, 'Better,')
    def test_limit(self):
        self.assertEqual(len(check_lines([self.words,self.words],FakeLinter(lint(7,17)),limit=1)),1)

    def test_rank_close_correction_above_unrelated_first_choice(self):
        word = Word('Rewamp',0,0,50,10)
        item = lint(0,6,suggestion='Remand')
        item.suggestions.append(N(replacement_text='Revamp',kind='replace'))
        result = check_lines([[word]],FakeLinter(item),filter_small_text=True)
        self.assertEqual(result[0].suggestion, 'Revamp')
        self.assertEqual(check_lines([[word]],FakeLinter(lint(0,6,suggestion='Remand'))), [])

    def test_personal_dictionary(self):
        def check(token, names):
            return check_lines([[Word(token,0,0,50,15)]], FakeLinter(lint(0,len(token),suggestion='Abides')), names)
        self.assertEqual(check('Abijesh',['Abijesh']), [])
        self.assertEqual(check('Abijseh',['Abijesh'])[0].suggestion, 'Abijesh')
        self.assertEqual(check('Abijech',['Abijesh','Abijeth']), [])

if __name__=='__main__': unittest.main()
