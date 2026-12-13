"""Map text lint spans back to screen rectangles. No OS dependencies."""
from dataclasses import dataclass
import re

# Design tools expose layer IDs, asset paths, links and shortcut labels to OCR.
# Skip spelling lints on these tokens, not ordinary prose elsewhere on the line.
def looks_like_identifier(token):
    token = token.strip(".,!?;:()[]{}\"'")
    return bool(re.search(r'[_/@\\#=]|\d|[a-z][A-Z]|[A-Za-z]\.[A-Za-z]', token)
                or (len(token) > 1 and token.isupper()))

@dataclass(frozen=True)
class Word:
    text: str
    x: float
    y: float
    w: float
    h: float

@dataclass(frozen=True)
class Issue:
    text: str
    kind: str
    message: str
    suggestion: str
    boxes: tuple


def spelling_distance(source, candidate):
    """Count insertions, deletions, replacements and adjacent transpositions."""
    previous = list(range(len(candidate) + 1))
    older = previous
    for i, a in enumerate(source, 1):
        row = [i]
        for j, b in enumerate(candidate, 1):
            cost = min(previous[j] + 1, row[-1] + 1, previous[j-1] + (a != b))
            if i > 1 and j > 1 and a == candidate[j-2] and source[i-2] == b:
                cost = min(cost, older[j-2] + 1)
            row.append(cost)
        older, previous = previous, row
    return previous[-1]


def spelling_choice(part, suggestions, dictionary, small_text, identifier):
    source = part.casefold()
    # Don't guess which person was meant if two saved names are equally close.
    if len(source) >= 4 and part.isalpha():
        nearby = [name for key, name in dictionary.items()
                  if abs(len(key) - len(source)) <= 1 and spelling_distance(source, key) == 1]
        if nearby:
            return nearby[0] if len(nearby) == 1 else ''
    if identifier:
        return ''
    budget = 1 if small_text else max(1, min(3, len(source) // 3))
    best = ''
    for proposal in suggestions:
        candidate = proposal.replacement_text or ''
        if not candidate or abs(len(source) - len(candidate)) > budget:
            continue
        distance = spelling_distance(source, candidate.casefold())
        if distance <= budget:
            best = candidate
            # Equal distance keeps Harper's original ordering.
            budget = distance - 1
    return best


def check_lines(lines, linter, ignored=(), limit=60, *, filter_small_text=False):
    dictionary = {s.casefold(): s for s in ignored}
    issues = []
    for words in lines:
        text = ' '.join(w.text for w in words)
        if not re.search(r'[A-Za-z]{2}', text):
            continue
        offsets, pos = [], 0
        for word in words:
            offsets.append((pos, pos + len(word.text), word))
            pos += len(word.text) + 1
        for lint in linter.lint(text, language='plaintext'):
            start, end = lint.span.start, lint.span.end
            if not (0 <= start < end <= len(text)):
                continue
            affected = [w for a, b, w in offsets if a < end and b > start]
            if not affected:
                continue
            part = text[start:end]
            raw_kind = str(lint.lint_kind).lower()
            is_spell = 'spell' in raw_kind or 'misspell' in str(lint.message).lower()
            if part.strip('.,!?;:()\"\'').casefold() in dictionary:
                continue
            # Avoid typographic/style suggestions on deliberate design copy.
            if any(s in raw_kind for s in ('style', 'capitalization', 'formatting', 'punctuation', 'typography', 'readability', 'wordiness', 'enhancement')):
                continue
            suggestions = lint.suggestions
            suggestion = ''
            small_text = filter_small_text and all(w.h < 12 for w in affected)
            if is_spell:
                identifier = any(looks_like_identifier(w.text) for w in affected)
                suggestion = spelling_choice(part, suggestions, dictionary, small_text, identifier)
                if not suggestion:
                    continue
            elif small_text:
                continue
            elif suggestions:
                first = suggestions[0]
                replacement = first.replacement_text or ''
                kind = getattr(first.kind, 'name', str(first.kind)).lower()
                if 'remove' in kind:
                    suggestion = '(remove)'
                elif 'insert' in kind:
                    suggestion = part + replacement
                else:
                    suggestion = replacement
            boxes = tuple((w.x, w.y, w.w, w.h) for w in affected)
            issues.append(Issue(part, 'spelling' if is_spell else 'grammar', str(lint.message), suggestion, boxes))
            if len(issues) >= limit:
                return issues
    return issues
