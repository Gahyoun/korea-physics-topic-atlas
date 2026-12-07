"""Render numbered method citations and a bibliography with return links."""
import json
import re
from collections import defaultdict
from html import escape


def render_methods(folder):
    template = (folder / "stemm-methods.html").read_text()
    sources = json.loads((folder / "method-references.json").read_text())
    appearances = defaultdict(list)
    numbers = {}

    def cite(match):
        key, place = match.groups()
        if key not in sources:
            raise KeyError(f"Unknown methods reference {key}")
        number = numbers.setdefault(key, len(numbers) + 1)
        anchor = f"cite-{key}-{len(appearances[key]) + 1}"
        appearances[key].append((anchor, place))
        label = escape(place)
        return (
            f'<sup class="method-cite"><a id="{anchor}" href="#ref-{key}" '
            f'data-ref="{key}" data-place="{label}" '
            f'aria-label="참고문헌 {number}, {label}">[{number}]</a></sup>'
        )

    body = re.sub(r"\{\{cite:([a-z0-9-]+)\|([^}]+)\}\}", cite, template)
    if set(sources) != set(appearances):
        raise ValueError("Every source must have at least one inline citation")

    entries = []
    for key in numbers:
        ref = {name: escape(str(value)) for name, value in sources[key].items()}
        if ref.get("doi"):
            source_link = f'<a href="https://doi.org/{ref["doi"]}">DOI {ref["doi"]}</a>'
        else:
            source_link = f'<a href="{ref["url"]}">자료 원문</a>'
        locations = " · ".join(
            f'<a href="#{anchor}">{escape(label)}</a>'
            for anchor, label in appearances[key]
        )
        entries.append(f'''<li id="ref-{key}" tabindex="-1">
            <p class="ref-biblio">{ref['authors']}. <cite>{ref['title']}</cite>. {ref['journal']} ({ref['year']}). {source_link}</p>
            <dl><dt>참고한 점</dt><dd>{ref['used']}</dd><dt>인용 이유</dt><dd>{ref['why']}</dd>
            <dt>인용 위치</dt><dd class="ref-context">{locations}</dd></dl></li>''')
    return body.replace("{{bibliography}}", "\n".join(entries))
