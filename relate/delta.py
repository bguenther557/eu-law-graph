"""Validate one immutable EU Law Graph append request. No I/O or authorization."""
import hashlib
import json
import re
import datetime as dt
import unicodedata
from urllib.parse import unquote


def require(ok, message):
    if not ok:
        raise ValueError(message)


def fields(obj, names, context):
    require(type(obj) is dict and obj.keys() == set(names.split()), context + ': fields')


def sha(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def digest(value, *excluded):
    if excluded:
        value = {k: v for k, v in value.items() if k not in excluded}
    return sha(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False))


def check_sha(value, context):
    require(type(value) is str and re.fullmatch('[a-f0-9]{64}', value), context)


def validate(request, predecessor, registry, known_units, *, existing_judgments=()):
    """Return None only on a consistent handoff. Caller supplies a trusted predecessor snapshot."""
    try:
        _validate(request, predecessor, registry, known_units, existing_judgments)
    except (TypeError, KeyError, IndexError, AttributeError, RecursionError, OverflowError) as exc:
        raise ValueError('malformed change or snapshot') from exc


def _validate(r, predecessor, registry, known, existing_judgments):
    fields(r, 'schema operation_id predecessor document_key source_sha256 official_url publication qa instrument cross', 'request')
    require(r['operation_id'] == digest(r, 'operation_id'), 'operation_id')
    _content(r, predecessor, registry, known, existing_judgments, draft=False)
    verify_qa(r)


def _draft(r, predecessor, registry, known):
    """No operation, submitted reports, QA lineage or pre-accepted cross reviews."""
    fields(r, 'schema predecessor document_key source_sha256 official_url publication qa instrument cross', 'draft')
    fields(r['qa'], 'author', 'draft author')
    require(re.fullmatch('[a-z][a-z0-9-]{1,63}', r['qa']['author']), 'draft author')
    _content(r, predecessor, registry, known, (), draft=True)


def _content(r, predecessor, registry, known, existing_judgments, *, draft):
    require(r['schema'] == 'akn4eu/change@1', 'schema')
    check_sha(predecessor, 'predecessor')
    require(r['predecessor'] == predecessor, 'stale predecessor')
    check_sha(r['source_sha256'], 'source_sha256')
    key = r['document_key']
    require(type(registry) is list and registry and len(set(registry)) == len(registry), 'registry')
    require(key not in registry, 'already registered')
    require(type(known) is dict and all(type(k) is type(v) is str for k, v in known.items()), 'known_units')
    require(not any(k.startswith(key + '/') for k in known), 'unit namespace collision')
    first_admission_sources(r)
    release(r, registry, known)
    nodes = inventory(r, draft=draft)
    new_judgments(r['instrument']['case_law'], known, existing_judgments)
    native_edges(r['instrument'], nodes)
    cross_edges(r, registry, known, nodes, draft=draft)


LANGUAGES = dict(zip(
    'bul ces dan deu ell eng est fin fra gle hrv hun ita lav lit mlt nld pol por ron slk slv spa swe'.split(),
    'bg cs da de el en et fi fr ga hr hu it lv lt mt nl pl pt ro sk sl es sv'.split(), strict=True))
DOCUMENT = re.compile(r'celex:(3[0-9]{4}[RLD][0-9]{4}|5[0-9]{4}XC(?:[0-9]{5}|[0-9]{4}\([0-9]{2}\))|0[0-9]{4}[RLD][0-9]{4}-[0-9]{8})@(oj|consolidated):([a-z]{3})')
LEGACY_GUIDE = 'commission-guidance:C2026-5252-FINAL@final:eng'
CRA_OJ = '52026XC06013'  # same work; do not assume verbatim identity between editions


# Literal English manifestations identified by the issuer, not by guessing a
# language slot or inferring a CELEX from a publication or filing number.
CELLAR = 'https://publications.europa.eu/resource/cellar/'
XHTML = {
    '32026R1755': ('b8c9e6d4-849c-11f1-bf5e-01aa75ed71a1.0006.03/DOC_1',
                   '93f8564657516539ac692fb02d3de91b4dfb42958906c4f5909db39fc384f45f'),
    '32002L0058': ('cb5af945-9d9f-40e6-acee-bd0c5bb4ed0a.0004.01/DOC_1',
                   '1b41bc43b88d8e8c2e9ea759e5ba0bad00cad268a5d6ffd1d4cee6fcc262cba8'),
    '32013R0611': ('63a1226b-de5f-11e2-9165-01aa75ed71a1.0006.03/DOC_1',
                   'e73fbcd3a04d621b5e82da7df13e992891d06ba388d77eaa9f3dcc4408e75f4c'),
    '32026R0881': ('e117d914-3c51-11f1-814f-01aa75ed71a1.0006.03/DOC_1',
                   '87e373481fb6df59f6634f6e9613a58b26d1617ac603c9f1df8258525911c0a9'),
    '32025R0302': ('e91f75d5-ef2b-11ef-981b-01aa75ed71a1.0006.03/DOC_1',
                   'a0b89676a743477ba1f7d1c074435dae31a835f6155928ab61b2623c76b13a32'),
    '32025R0301': ('36795cde-ef2b-11ef-981b-01aa75ed71a1.0006.03/DOC_1',
                   '052c6f97988fc7e0753c2fc64d7b9aa985b3aab309e4e6d7bfc54f11c4b83554'),
    '32024R1772': ('fa35ec94-328d-11ef-a61b-01aa75ed71a1.0006.03/DOC_1',
                   'ff97c2c669031563bfe256ae39a06f9d07b9136267577e447f1ac339265816c0'),
    '52023XC0914(01)': ('183d538e-5299-11ee-9220-01aa75ed71a1.0006.03/DOC_1',
                        'f4f9ca965ed4d5f2635cfce89c2b66d04a39ec6a406d11e8694717179d43fb01'),
    '52023XC0918(01)': ('2ee6f8bb-55be-11ee-9220-01aa75ed71a1.0006.03/DOC_1',
                        '911ba5e17c4c49b0d1f89a4fb1265e779d1919883c046a663f9bf844b179c027'),
    '32022L2555': ('9b84d482-85bd-11ed-9887-01aa75ed71a1.0006.03/DOC_1',
                   '6ee66d5c419d9a056fb98d94083cacf9b818803bd6b416435718e0d4919cb589'),
    '32022L2557': ('c4d36f49-85bc-11ed-9887-01aa75ed71a1.0006.03/DOC_1',
                   'fd1e80bbc7ee68a0b35fd51f4a2b618298258a58c6e7b8e0b971fb5cebb279d0'),
    '32023R2450': ('6e1f36df-76c8-11ee-99ba-01aa75ed71a1.0006.03/DOC_1',
                   '2cd8c00639dce506d2d8335d0529f4cb71d6380863039d35e099e141cd3b94f3'),
    '52025XC04990': ('33a7b2c1-8f71-11f0-bfe2-01aa75ed71a1.0006.03/DOC_1',
                     '6456eb1c538582267e62309165e417d4ac04387aad34d4e5dd7a9b1a63b2b7a9'),
    '52026XC03712': ('81a39818-7e58-11f1-bf5e-01aa75ed71a1.0006.03/DOC_1',
                     '3059d700e8375e076398a0b26ac3e971bc847a444259ecc345db151c8bafe4d7'),
}
NEWSROOM = 'https://ec.europa.eu/newsroom/dae/redirection/document/'
ENISA = 'enisa-guidance:ISBN9789292047047-V1.0@final:eng'
# key -> (exact PDF URL, digest, document date). For ENISA use the publisher's
# release date; the cover gives month and version, not a separate adoption day.
FINAL_GUIDANCE = {
    ENISA: ('https://www.enisa.europa.eu/sites/default/files/2025-06/'
            'ENISA_Technical_implementation_guidance_on_cybersecurity_risk_management_measures_version_1.0.pdf',
            'f03186edb047ece269ab9deeb3f0ec6172582ccc577617f0eb79e9bf96a7021b', '2025-06-26'),
    'commission-guidance:C2025-5053-FINAL@final:eng': (NEWSROOM + '112455',
        'fe39f41d061184a913c32f1f92aaaa30a096858fa168c6053e22a19eef58910e', '2025-07-29'),
    'commission-guidance:C2025-5052-FINAL@final:eng': (NEWSROOM + '112367',
        '298bf8677884b333fae6d5f84aac947f45a59dff6027ca038ba08615092fd82f', '2025-07-29'),
    'commission-guidance:C2025-7719-FINAL@final:eng': (NEWSROOM + '118340',
        '13481bd90108505c477165c8aefb13dbe7a83847bad0e983e09115f78aeefe78', '2025-11-19'),
}


_COMMISSION = re.compile(r'commission-guidance:C((?:19[6-9]|20[0-9])[0-9])-([1-9][0-9]{0,5})-FINAL@final:eng')


def commission(key):
    return type(key) is str and key != LEGACY_GUIDE and _COMMISSION.fullmatch(key) is not None


# German federal statutes in the consolidated edition of the Federal Ministry of Justice.
# Closed list: slug -> document number of the service, official abbreviation, date of issue,
# date of promulgation, first promulgation. A later wording of an admitted statute is no new work.
GII = 'https://www.gesetze-im-internet.de/'
FEDERAL = {
    'bsig_2025': ('BJNR12D0B0025', 'BSIG', '2025-12-02', '2025-12-05', 'BGBl. 2025 I Nr. 301'),
    'bdsg_2018': ('BJNR209710017', 'BDSG', '2017-06-30', '2017-07-05', 'BGBl. I 2017 S. 2097'),
    'tkg_2021': ('BJNR185810021', 'TKG', '2021-06-23', '2021-06-28', 'BGBl. I 2021 S. 1858'),
}
_STATUTE = re.compile(r'gii:([a-z0-9]+(?:[_-][a-z0-9]+)*)(?:@([0-9]{4}-[0-9]{2}-[0-9]{2}):deu)?')


def federal(key):
    """(slug, date of the wording) of a listed statute, otherwise None."""
    m = _STATUTE.fullmatch(key) if type(key) is str else None
    return m.groups() if m and m[1] in FEDERAL and m[2] else None


def pdf_key(key):
    """Reserved issuer-PDF namespace, including unsupported spellings. Never normalize a key."""
    return type(key) is str and ('-guidance:' in key.casefold()
                                 or (key.startswith('celex:') and '@final:' in key.casefold()))


def bind_pdf_digest(key, h):
    if h == NIS_HASH:
        require(key == f'celex:{NIS_NOTICE}@oj:eng', 'source_sha256: corrigendum is not an original')
    for code, (_, pin) in XHTML.items():
        if h == pin:
            require(key == f'celex:{code}@oj:eng', 'source_sha256: registered XHTML pin mismatch')
    if key == 'celex:32026R1755@oj:eng':
        require(h == XHTML['32026R1755'][1], 'source_sha256: official XHTML')
    # Reverse check prevents moving pinned bytes under a CELEX or a sibling work.
    if not pdf_key(key) and not any(h == pin[1] for pin in FINAL_GUIDANCE.values()):
        return False
    if commission(key) and key not in FINAL_GUIDANCE:
        check_sha(h, 'source_sha256: final PDF')
        require(all(h != pin[1] for pin in FINAL_GUIDANCE.values()), 'misassigned final PDF digest')
        return True
    require(type(key) is str and key in FINAL_GUIDANCE, 'unregistered final PDF expression')
    require(h == FINAL_GUIDANCE[key][1], 'source_sha256: final PDF')
    return True


def bind_pdf_source(key, url, h):
    if bind_pdf_digest(key, h):
        official(key, url)
        return True
    require(not (type(url) is str and url.startswith(NEWSROOM)), 'official_url: displaced Commission PDF')
    if url == NIS_URL or h == NIS_HASH:
        require((key, url, h) == (f'celex:{NIS_NOTICE}@oj:eng', NIS_URL, NIS_HASH), 'corrigendum binding')
    for code, (suffix, pin) in XHTML.items():
        if url == CELLAR + suffix or h == pin:
            require((key, url, h) == (f'celex:{code}@oj:eng', CELLAR + suffix, pin),
                    'source_sha256: official XHTML')
    require(not any(url == pin[0] for pin in FINAL_GUIDANCE.values()), 'misassigned final PDF URL')
    return False


def check_discovery_pdf(key, url, h):
    """Keep unrelated catalogue leads discoverable; do not extend the handoff allowlist."""
    if (type(key) is str and not key.casefold().startswith(('commission-guidance:', 'enisa-guidance:'))
            and not any(url == p[0] or h == p[1] for p in FINAL_GUIDANCE.values())):
        return False
    return bind_pdf_source(key, url, h)


def bind_pdf_metadata(key, meta):
    """Identity mirrors only. Full metadata, source QA and authorization are separate gates."""
    require(type(key) is str and key in FINAL_GUIDANCE, 'unregistered final PDF expression')
    url, h, day = FINAL_GUIDANCE[key]
    require(type(meta) is dict and meta.get('document_key') == key and 'celex' in meta
            and meta['celex'] is None and meta.get('document_date') == day
            and meta.get('akn4eu_frbr_language') == 'en' and meta.get('akn4eu_root_element') == 'doc'
            and meta.get('akn4eu_frbrprescriptive') is False
            and meta.get('akn4eu_document_name') == ('REPORT' if key == ENISA else 'COMMUNIC')
            and (key != ENISA or meta.get('publication_date') == day), 'final PDF metadata')
    ledger = meta.get('source_attributions')
    require(type(ledger) is dict and ledger.get('schema') == 'eu-legal-to-json/source-attribution@1.0',
            'final PDF attribution ledger')
    rows = ledger.get('records')
    provider = 'European Union Agency for Cybersecurity' if key == ENISA else 'European Union'
    require(type(rows) is list and len(rows) == 1 and type(rows[0]) is dict
            and rows[0].get('id') == 'official' and rows[0].get('provider') == provider
            and rows[0].get('official_url') == url and rows[0].get('source_sha256') == h,
            'final PDF source attribution')
    # Historical HOLD/discovery envelopes lack publication and verification entirely.
    # A full issuer record must distinguish unknown publication from a missing field.
    if 'publication_date' in meta or 'verified_on' in rows[0] or 'notice' in rows[0]:
        require('publication_date' in meta and 'verified_on' in rows[0], 'final PDF dates')
        published = _published(meta)
        verified = date(rows[0]['verified_on'])
        require(date(day) <= verified and (published is None or date(day) <= published <= verified),
                'final PDF dates')


_CELLAR_ITEM = re.compile(r'[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}\.(?!0000)[0-9]{4}\.(?!00)[0-9]{2}/DOC_1')


def _oj_media(key, url):
    """Return the required new-edition profile; an opaque CELLAR slot is not a language."""
    if federal(key):
        return 'application/zip'
    if type(url) is not str:
        return None
    if url.startswith(CELLAR):
        if any(url == CELLAR + p[0] for p in XHTML.values()):
            return None
        item = url[len(CELLAR):]
        registered = [p[0] for p in XHTML.values()] + [NIS_URL[len(CELLAR):]]
        require(_CELLAR_ITEM.fullmatch(item) and item[:36].replace('-', '') != '0' * 32
                and all(item[:36] != other[:36] for other in registered),
                'official_url: reserved or malformed CELLAR item')
        media = 'application/xhtml+xml'
    elif '/TXT/PDF/' in url:
        media = 'application/pdf'
    else:
        return None
    code, lang = expression(key)
    require(code and lang == 'en' and code not in XHTML and key.endswith('@oj:eng')
            and '(' not in code and int(code[1:5]) >= 2023, 'official_url: unsupported OJ edition')
    return media


def _act_edition(key, meta):
    if key == 'celex:32026R1755@oj:eng':
        require(type(meta) is dict and meta.get('document_key') == key and meta.get('celex') == '32026R1755'
                and meta.get('akn4eu_root_element') == 'act' and meta.get('akn4eu_frbr_language') == 'en'
                and meta.get('akn4eu_frbrprescriptive') is True
                and (meta.get('akn4eu_document_name'), meta.get('document_date'), meta.get('publication_date'))
                == ('REG_IMPL', '2026-07-20', '2026-07-21'), 'implementing act edition')


def bind_pdf_member(c):
    """Recheck the pin even on a self-consistently rehashed handoff."""
    require(type(c) is dict, 'invalid PDF member')
    key, h = c.get('document_key'), c.get('source_sha256')
    inst, pub = c.get('instrument'), c.get('publication')
    meta = inst.get('metadata') if type(inst) is dict else None
    if not bind_pdf_source(key, c.get('official_url'), h):
        require(not (type(meta) is dict and pdf_key(meta.get('document_key'))) and
                not (type(pub) is dict and pdf_key(pub.get('document_key'))), 'displaced final PDF metadata')
        media = _oj_media(key, c.get('official_url'))
        if key == 'celex:32026R1755@oj:eng':
            _act_edition(key, meta)
            validate_attributions(c)
        elif media is None:
            if type(meta) is dict and type(meta.get('source_attributions')) is dict:
                rows = meta['source_attributions'].get('records')
                require(type(rows) is list and all(type(s) is dict and 'manifestation' not in s for s in rows),
                        'displaced manifestation')
            return False
        else:
            _bind_manifestation(c, media)
    elif key in FINAL_GUIDANCE:
        bind_pdf_metadata(key, meta)
    else:
        _bind_manifestation(c, 'application/pdf')
    require(type(pub) is dict and pub.get('document_key') == key and pub.get('source_sha256') == h,
            'final PDF publication binding')
    if key not in FINAL_GUIDANCE or inst.get('schema') == 'akn4eu/legal-mapping@1.0.0':
        _release_flags(c)
        public_json(c, change_evidence=True)
    return True


def bind_pdf_order(q):
    """The journal, recovery and wire validators must agree on every selected PDF."""
    changes = q.get('changes', [])
    issues = q.get('issues', {})
    require(type(changes) is list and type(issues) is dict, 'invalid PDF order')
    selected, urls, hashes = set(), set(), set()
    for c in changes:
        if not bind_pdf_member(c):
            continue
        key = c['document_key']
        require(c.get('schema') == 'akn4eu/change@1' and c.get('predecessor') == q.get('predecessor')
                and c.get('operation_id') == digest(c, 'operation_id'), 'final PDF member commitment')
        require(key not in selected and type(issues.get(key)) is int and issues[key] > 0,
                'duplicate or unbound final PDF')
        require(c['official_url'] not in urls and c['source_sha256'] not in hashes, 'aliased edition')
        urls.add(c['official_url'])
        hashes.add(c['source_sha256'])
        selected.add(key)
    require({k for k in selected if pdf_key(k)} == {k for k in issues if pdf_key(k)}, 'unmatched final PDF issue')
    if selected:
        revisions = q.get('revisions')
        require(type(revisions) is list and all(type(row) is dict and not pdf_key(row.get('issue_key'))
                for row in revisions), 'final PDF is not a revision issue')
        require(type(q.get('run_id')) is str and q.get('document_key') == 'batch:' + q['run_id']
                and q.get('source_sha256') == digest([c.get('source_sha256') for c in changes]),
                'final PDF batch commitment')
    return bool(selected)


def issue_date(celex):
    return date(f'{celex[1:5]}-{celex[7:9]}-{celex[9:11]}')


def date(value):
    require(type(value) is str and re.fullmatch('[0-9]{4}-[0-9]{2}-[0-9]{2}', value), 'date')
    try:
        return dt.date.fromisoformat(value)
    except ValueError:
        raise ValueError('invalid date') from None


def expression(key):
    if key in FINAL_GUIDANCE or commission(key):
        return None, 'en'
    if federal(key):
        require(date(federal(key)[1]) >= date(FEDERAL[federal(key)[0]][3]), 'expression')
        return None, 'de'
    result = DOCUMENT.fullmatch(key)
    require(result, 'expression')
    celex, edition, language = result.groups()
    require(int(celex[1:5]) >= 1951, 'expression')
    if '(' in celex:
        require(issue_date(celex) < dt.date(2023, 10, 1) and int(celex[-3:-1]) > 0, 'expression')
    else:
        if celex.startswith('5'):
            require(int(celex[1:5]) >= 2023, 'expression')
        require(int(celex.split('-')[0][7 if celex[0] == '5' else 6:]) > 0, 'expression')
    require(language in LANGUAGES and celex.startswith('0') == (edition == 'consolidated'), 'expression')
    if edition == 'consolidated':
        d = celex[-8:]
        date(f'{d[:4]}-{d[4:6]}-{d[6:]}')
    return celex, LANGUAGES[language]


def official(key, url):
    celex, lang = expression(key)
    if federal(key):
        require(url == GII + federal(key)[0] + '/xml.zip', 'official_url: federal statute')
        return
    if key in FINAL_GUIDANCE:
        require(url == FINAL_GUIDANCE[key][0], 'official_url: final PDF')
        return
    if commission(key):
        require(type(url) is str and re.fullmatch(re.escape(NEWSROOM) + r'[1-9][0-9]{0,9}', url)
                and all(url != pin[0] for pin in FINAL_GUIDANCE.values()), 'official_url: final PDF')
        return
    if lang == 'en' and celex in XHTML and url == CELLAR + XHTML[celex][0]:
        return
    if _oj_media(key, url) == 'application/xhtml+xml':
        return
    base = 'https://eur-lex.europa.eu/legal-content/' + lang.upper() + '/TXT/'
    require(url in [base + fmt + '?uri=CELEX:' + celex for fmt in ('', 'PDF/', 'HTML/')], 'official_url')


PRIVATE = re.compile(
    r'[\x00-\x08\x0b-\x1f\x7f-\x9f\u200b-\u200f\u202a-\u202e\u2066-\u2069\ufeff]'
    r'|(?:https?|file|s?ftp|ssh|mailto|data):(?:/|\S+@)|(?:drive|docs)\.google\.com|(?:^|\s)//\w'
    r'|[\w.%+-]@[\w.-]+\.[a-z]{2,}|(?:^|[\s\"\'(])(?:~?/|[a-z]:[\\/]|\\\\)(?:\w+[\\/])'
    r'|(?:password|secret|confidential|private[_ -]?key|bearer|token|api[_ -]?key|authorization)\s*[:=]|\bbearer\s+\S+'
    r'|gh[pousr]_[a-z\d]{20}|github_pat_|-----BEGIN [\w ]*PRIVATE KEY|\bsk-[a-z\d_-]{20}', re.I)


# Only in the exact-source columns of the closed change schema. Each quote
# (including mirrors and prior evidence) still has to resolve byte-for-byte
# against its designated text. Never accept arbitrary paths on an EU domain.
CITATION_URL = re.compile(
    r"(?:^|(?<=[\s(\[<\"'‘“]))(?:"
    r'https?://data\.europa\.eu/eli/(?:reg|dir|dec|reg_impl|reg_del|dir_impl|dir_del|dec_impl|dec_del|C)'
    r'/[0-9]{4}/[1-9][0-9]{0,5}/(?:oj|[0-9]{4}-[0-9]{2}-[0-9]{2})'
    r'|https://eur-lex\.europa\.eu/legal-content/([A-Z]{2})/TXT/(?:HTML/|PDF/)?\?uri=CELEX:'
    r'([0356][0-9]{4}[A-Z]{1,2}[0-9]{4,5}(?:\([0-9]{2}\)|-[0-9]{8})?)'
    r'|https://www\.enisa\.europa\.eu/publications/nis2-technical-implementation-guidance'
    r")(?![\w/])(?=[)\]>\"'’”.,;:]{0,6}(?:\s|$))")  # an amending act prints ).’; after the reference
VERBATIM = frozenset(('text', 'quote', 'quote_verbatim', 'source_quote', 'target_quote'))


def screen_citation(match):
    lang, code = match.groups()
    if code:
        require(lang.lower() in LANGUAGES.values(), 'unsafe language in citation')
        if code.startswith('6'):
            require(re.fullmatch(r'6[0-9]{4}[CT]J[0-9]{4}', code) and int(code[-4:]), 'unsafe case citation')
        else:
            edition = 'consolidated' if code.startswith('0') else 'oj'
            language = next(k for k, v in LANGUAGES.items() if v == lang.lower())
            try:
                expression(f'celex:{code}@{edition}:{language}')
            except ValueError:
                raise ValueError('unsafe document citation') from None
    return ' '


# Passive references printed in the two pinned final Commission PDFs. Only
# screen an exact citation token in a verbatim field of its own edition.
# Map a PDF line break to one space for comparison only. Never fetch a link.
_PDF_CITATIONS = {
    'commission-guidance:C2025-5053-FINAL@final:eng': frozenset((
        'd8cc996f842038f80a70c9dac49bc0a9c29a4a19ce2645d1e2c189714b38d3e9',  # p. 3
    )),
    'commission-guidance:C2025-5052-FINAL@final:eng': frozenset((
        '1a9f1b8add072a98198b8da0b62eef4518ea49c75b497b2c9e2f1461b5055ce1',  # p. 26
        '0867681e2f24ab02ccdea8a2049088241082e00ac2f8113386478912ad855c3f',  # p. 42
        'a05d15f2924441ae7d847eae8741ff2f0cc485692b2f542f078a3300fa882f07',  # p. 43
        'a6f6e0128fde60084f8e882876e0cb78e1c327e0a3c63a027c99e775ddf2d821',  # p. 47
        '425dfed4b57cb931cc14a1cbb7bbf93d019e53b028579b4b8c3878abee419d5d',  # p. 52
        '41867cf57d0104797cb0d8c1f0e3fe27e17b82baad069f94fa40403e3d30e40f',  # p. 82
        '1232370c1d2cab7948736bec8961995a8ede68c0d797feadd88f8ff05501a376',  # p. 106
        '0c7e93482bbba96cc1e45ee3948c403dfda86551c39260e55708746d1add42c8',  # p. 108
        '825de38ba5bb9440278c2fd46fb0f24f06329d80860ac5b6124ffa8275677609',  # p. 108
        '795d051efc0f0feadde1cb65d31e585df1f4160fcd7746ff341f1a7528673180',  # p. 108
        '211a65b1d6c0c7edf16469a3bd7875c1b6220fac65a8bdfc9fb5e88444c4ae5e',  # p. 108
        '2e06cfa0bfda5ae18566a1a4f0ebeaf1900cde3345535160ba2a26937210c960',  # p. 108
        '135708852e7e7657f482488305c30c0a0af36ca3a3f4e22b7827812d5243f2aa',  # p. 108
        '6dc91a4d0e05196825f151f46b6d98ee2d08d75adc2b841feda385a81b60c581',  # p. 122
        'd02f6a625ecf4f0d509d0c356b8e62e16efbea942465d3d4936b59b9e2d3343c',  # p. 131
        '291500104cbc083b0e17bc621f9cec6c82f97dc7f71fe7f09002e90a7e5ab932',  # p. 131
        '27b9f7a0f23a02b9bf9da645afaa95b9a525d1451ef4b8742bb34f23d478424c',  # p. 131
    )),
}
_PRINTED_URL = re.compile(r'(?<!\S)https://(?:[^\s]{1,256}[-.][ \n]{1,2})?[^\s]{1,256}(?=\s|$)')


def _printed(match, allowed):
    value = match[0].rstrip('.,;')
    if sha(' '.join(value.split())) in allowed:
        return ' '
    return match[0]


# Closed routes only. A host suffix, open URL prefix or percent-decoded path is never authority.
_SLUG = r'(?=[a-z0-9-]{1,96}(?:_en)?(?:[)\]>\"\'’”.,;:\s]|$))[a-z0-9]+(?:-[a-z0-9]+)*'
_OFFICIAL_REFERENCE = re.compile(
    r"(?:^|(?<=[\s(\[<\"'‘“]))https://(?:"
    r'ec\.europa\.eu/newsroom/dae/redirection/document/[1-9][0-9]{0,9}'
    r'|eur-lex\.europa\.eu/eli/(?:reg|dir|dec|reg_impl|reg_del|dir_impl|dir_del|dec_impl|dec_del|C)'
    r'/[0-9]{4}/[1-9][0-9]{0,5}/oj/eng'
    r'|digital-strategy\.ec\.europa\.eu/en/library/' + _SLUG +
    r'|commission\.europa\.eu/publications/' + _SLUG + r'_en'
    r'|www\.enisa\.europa\.eu/publications/' + _SLUG +
    r")(?![\w/])(?=[)\]>\"'’”]*[.,;:]?(?:\s|$))")


def _screen_reference(match):
    # Do not let an otherwise eligible slug hide a sensitive token.
    require(not PRIVATE.search(match[0].split('/', 3)[-1]), 'private or unsafe citation')
    return ' '


def _reference_fields(change):
    """Only a bound source node or a literal slice of that node, including exact mirrors."""
    key, url = change.get('document_key'), change.get('official_url')
    if change.get('schema') != 'akn4eu/change@1' or type(key) is not str:
        return ()
    media = ('application/pdf' if commission(key) and key not in FINAL_GUIDANCE else _oj_media(key, url))
    if not media:
        return ()
    _bind_manifestation(change, media)
    inst, places, texts = change['instrument'], set(), {}
    nodes = inst['nodes'] + inst['headings']
    for node in nodes:
        ref, text = node['canonical_ref'], node['text']
        if ref.startswith(key + '/') and 'https://' in text and node['text_sha256'] == sha(text):
            texts[ref] = text
            places.add((id(node), 'text'))
    if not texts:
        return ()

    def admit(anchor, field):
        ref, quote = anchor['canonical_ref'], anchor[field]
        if ref not in texts or 'https://' not in quote:
            return False
        text = texts[ref]
        if field == 'quote':
            require(anchor['document_key'] == key and anchor['node_text_sha256'] == sha(text), 'citation owner')
        check_quote(anchor, quote, text)
        places.add((id(anchor), field))
        return True

    edges = list(inst['canonical_edges'])
    for node in nodes + inst['case_law']:
        for name in ('outbound_relations', 'inbound_relations'):
            edges.extend(node.get(name, []))
    for edge in edges:
        for anchor in edge['evidence_anchors']:
            if admit(anchor, 'quote_verbatim'):
                side = anchor['role']
                require(side in ('source', 'target') and edge[side+'_canonical_ref'] == anchor['canonical_ref']
                        and edge[side+'_quote'] == anchor['quote_verbatim'], 'citation mirror')
                places.add((id(edge), side+'_quote'))
    for group in ('edges', 'unresolved', 'rejected'):
        for edge in change['cross'][group]:
            for anchor in edge['evidence']:
                admit(anchor, 'quote')
    return places


def public_json(x, field=None, depth=0, *, change_evidence=False):
    _printed_pins, contextual = (), ()
    if depth == 0 and change_evidence and type(x) is dict:
        key = x.get('document_key')
        try:
            contextual = _reference_fields(x)
        except (KeyError, TypeError, IndexError, AttributeError) as exc:
            raise ValueError('malformed citation context') from exc
        if type(key) is str and key in _PDF_CITATIONS and (
                x.get('official_url'), x.get('source_sha256')) == FINAL_GUIDANCE[key][:2]:
            _printed_pins = _PDF_CITATIONS[key]
    _screen(x, field, depth, change_evidence, _printed_pins, contextual)


def _screen(x, field, depth, change_evidence, _printed_pins, contextual, owner=None):
    require(depth < 32, 'unsafe nesting')
    if type(x) is dict:
        for k, v in x.items():
            require(type(k) is str, 'JSON keys')
            _screen(v, k, depth+1, change_evidence, _printed_pins, contextual, id(x))
    elif type(x) is list:
        for item in x:
            _screen(item, None, depth+1, change_evidence, _printed_pins, contextual)
    elif type(x) is str:
        if field not in ('official_url', 'subject'):  # exact allowlist on every permitted occurrence
            if change_evidence and field in VERBATIM:
                if (owner, field) in contextual:
                    x = _OFFICIAL_REFERENCE.sub(_screen_reference, x)
                if _printed_pins:
                    x = _PRINTED_URL.sub(lambda match: _printed(match, _printed_pins), x)
                x = CITATION_URL.sub(screen_citation, x)  # temporary screening copy; never rewrite the source
            decoded = unicodedata.normalize('NFKC', x)
            for _ in range(5):
                require(not PRIVATE.search(decoded), 'private or unsafe text')
                if '%' not in decoded:
                    break
                nxt = unicodedata.normalize('NFKC', unquote(decoded))
                if nxt == decoded:
                    break
                decoded = nxt
            else:
                raise ValueError('unsafe text encoding')
    else:
        require(x is None or type(x) in (bool, int), 'unsafe JSON type')


def _release_flags(r):
    flags = 'public rights_cleared privacy_checked official_verified'
    grant = r.get('publication')
    fields(grant, flags + ' source_sha256 document_key', 'publication')
    require(all(grant[k] is True for k in flags.split()) and grant['document_key'] == r['document_key'] and
            grant['source_sha256'] == r['source_sha256'], 'publication')


def release(r, registry, known):
    key = r['document_key']
    official(key, r['official_url'])
    bind_pdf_source(key, r['official_url'], r['source_sha256'])
    media = _oj_media(key, r['official_url'])
    if media:
        _bind_manifestation(r, media)
    _release_flags(r)
    require(not (LEGACY_GUIDE in registry and work(key) == CRA_OJ), 'already registered: guidance work')
    for old in registry:
        if old != LEGACY_GUIDE:
            expression(old)
        require(any(ref.startswith(old + '/') and text.strip() for ref, text in known.items()), 'registry text')
    public_json(r, change_evidence=True)


GATES = ('status endpoint_integrity quote_fidelity semantic_tuple_uniqueness '
         'reasoning_target_coherence cross_edge_reasoning_duplicate template_detection '
         'confidence_gate family_contract_0_2_0 structural_gate').split()
ACT_TYPES = {'R': ('REG', 'REG_IMPL', 'REG_DELEG'), 'L': ('DIR', 'DIR_IMPL', 'DIR_DELEG'),
             'D': ('DEC', 'DEC_IMPL', 'DEC_DELEG')}
NODE_IDS = {'recital': r'recital-[0-9]+[a-z]?', 'article_paragraph': r'article-Art[0-9]+[a-z]*-Para[0-9]+[a-z]*',
            'annex_point': r'annex-[A-Za-z0-9_.-]+', 'heading': r'heading-[A-Za-z0-9_.-]+'}


# Section, subsection and numbered definition are units, so are the numbered rows of an annex.
# Two sections in force under one number both carry the serial of their official norm number.
_NO = '[1-9][0-9]*[a-z]*'
FEDERAL_IDS = {'article_paragraph': rf'par-{_NO}(?:-ne[0-9]{{4}})?(?:-abs-{_NO})?(?:-nr-{_NO})?',
               'annex_point': rf'annex-{_NO}-nr-{_NO}(?:\.{_NO})*', 'heading': NODE_IDS['heading']}
_CITE = dict(par='§', annex='Anlage', abs='Abs.', s='Satz', nr='Nr.', bst='Buchst.', dbst='Doppelbuchst.')
_STEP = re.compile(r'(?:^|-)(par|annex|abs|s|nr|bst|dbst)-([0-9a-z.]+)')
_BELOW = re.compile(r'((?:s|nr|bst|dbst)-[0-9a-z]+(?:-(?:s|nr|bst|dbst)-[0-9a-z]+)*)@([0-9]+)-([0-9]+)')


def cite(key, local):
    """Usual German citation of an address: par-30-abs-2-s-2-nr-4 -> § 30 Abs. 2 Satz 2 Nr. 4 BSIG."""
    return ' '.join(f'{_CITE[k]} {v}' for k, v in _STEP.findall(local)) + ' ' + FEDERAL[federal(key)[0]][1]


def segments(text, spec):
    """Sentences, numbers and letters below a unit: address -> (start, end) in its text.

    The text is stored once. Numbers and letters are printed, sentences are counted.
    """
    found, last = {}, {}
    for item in spec.split(' ') if spec else ():
        m = _BELOW.fullmatch(item)
        require(m, 'segment syntax')
        name, a, b = m[1], int(m[2]), int(m[3])
        above, kind, number = re.fullmatch('(?:(.+)-)?(s|nr|bst|dbst)-([0-9a-z]+)', name).groups()
        low, high = found[above] if above else (0, len(text))
        require(name not in found and low <= a < b <= high, 'segment range')
        part, before = text[a:b], last.get(above)
        if kind == 's':
            n = before[1] + 1 if before else 1
            require(number == str(n) and (not before or before[0] == 's' and before[2] < a) and
                    not text[before[2] if before else low:a].strip(), 'sentence count')
        else:
            require(re.match(re.escape(number + ('.' if kind == 'nr' else ')')) + r'\s', part) and
                    (a == 0 or text[a - 1].isspace()) and
                    (not before or before[0] == kind and before[2] <= a), 'printed number')
        found[name], last[above] = (a, b), (kind, int(number) if kind == 's' else number, b)
    for above, (kind, n, end) in last.items():
        if kind == 's':
            require(n > 1 and not text[end:found[above][1] if above else len(text)].strip(), 'sentence count')
    return found


def pinpoint(text, spec, start, end):
    """Deepest address that contains the passage, or an empty string."""
    hits = [(b - a, name) for name, (a, b) in segments(text, spec).items() if a <= start and end <= b]
    return min(hits)[1] if hits else ''


def array(value, context, nonempty=False):
    require(type(value) is list and (not nonempty or value), context + ': list')
    return value


def prose(value, context):
    require(type(value) is str and any(c.isalnum() for c in value) and value.strip().casefold()
            not in ('todo', 'tbd', 'n/a', 'unknown', 'placeholder'), context)
    return value


def strings(values, context, required=False):
    for value in array(values, context, required):
        prose(value, context)


# Closed exception at FIRST admission, not a second work or a revision of an
# existing unit. Only the exact EN manifestations and the full paragraph are
# supported. Source reflow is frozen; neither fuzzy matching nor URL inference.
NIS_KEY = 'celex:32022L2555@oj:eng'
NIS_UNIT = NIS_KEY + '/article-Art19-Para1'
NIS_NOTICE = '32022L2555R(04)'
NIS_DATE = '2023-12-22'
NIS_URL = CELLAR + '8df003b8-a087-11ee-b164-01aa75ed71a1.0002.03/DOC_1'
NIS_HASH = 'fa8913a509771efdab0418a38f7381f1d01b8340d9638ff004b7d2f418172c75'
NIS_ORIGINAL = 'ba2b7b20c54f83f22ca5eba1be0b145b5151341eba10842e6d9c00a29f7fe720'
NIS_READING = '213e2bb268f797b5ee332fbb236829fb43fc6d1e1cc13c4deaad925db87b1d0b'
_NIS_QUOTE = ('On page 125, Article 19(1), first sentence: '
              'for: ‘1. The Cooperation Group shall, on 17 January 2025, establish, with the assistance …’, '
              'read: ‘1. The Cooperation Group shall, by 17 January 2025, establish, with the assistance …’.')
_NIS_CREDIT = ('© European Union. Directive (EU) 2022/2555, OJ L 333, 27 December 2022, pp. 80–152, '
               'original English edition. Publications Office of the European Union, EUR-Lex. '
               'Whitespace reflowed. Article 19(1) is a derived reading applying the English corrigendum '
               '32022L2555R(04); the original is preserved. Not an authentic or consolidated edition. '
               'No endorsement or relicensing of third-party material.')


def _nis_records(original, verified_on):
    require(isinstance(original, str) and sha(original) == NIS_ORIGINAL and original[32:34] == 'on',
            'NIS2: original Article 19(1)')
    require(date(verified_on) >= date(NIS_DATE), 'NIS2: premature verification')
    path, pin = XHTML['32022L2555']
    return [dict(id='official', provider='European Union', official_url=CELLAR + path,
                 source_sha256=pin, verified_on=verified_on, notice=_NIS_CREDIT),
            dict(id='official-r04', provider='European Union', official_url=NIS_URL, source_sha256=NIS_HASH,
                 verified_on=verified_on, celex=NIS_NOTICE, published_on=NIS_DATE, language='en',
                 notice='© European Union. OJ L, 2023/90206, 22 December 2023. English corrigendum. '
                        'Read together with the original English text; not an official consolidation.',
                 canonical_ref=NIS_UNIT, locator='Page 125, Article 19(1), first sentence',
                 quote=_NIS_QUOTE, quote_sha256=sha(_NIS_QUOTE), oj_text=original,
                 oj_text_sha256=NIS_ORIGINAL, start=32, before='on', after='by', text_sha256=NIS_READING)]


def nis_reading(records, unit):
    """Verify the complete source pair and both readings independently of admission flags."""
    require(type(records) is list and len(records) == 2 and all(type(x) is dict for x in records),
            'NIS2: original and EN R(04) required')
    original = records[1].get('oj_text')
    expected = _nis_records(original, records[1].get('verified_on'))
    require(digest(records) == digest(expected), 'NIS2: notice or attribution drift')
    corrected = original[:32] + 'by' + original[34:]
    require(unit['canonical_ref'] == NIS_UNIT and unit['type'] == 'article_paragraph' and
            unit['locator'] == 'Article 19(1)' and unit['text'] == corrected and
            unit['text_sha256'] == sha(corrected) == NIS_READING, 'NIS2: corrected reading drift')
    return dict(text_basis='derived_corrigendum', text_source_celex=NIS_NOTICE,
                notice_date=NIS_DATE, text_as_of=NIS_DATE, oj_text=original, oj_text_sha256=NIS_ORIGINAL)


def _nis_node(inst):
    nodes = [n for n in inst['nodes'] if n['id'] == 'article-Art19-Para1' or
             n['canonical_ref'] == NIS_UNIT or n['locator'] == 'Article 19(1)' or
             n['text_sha256'] in (NIS_ORIGINAL, NIS_READING)]
    require(len(nodes) == 1 and nodes[0]['id'] == 'article-Art19-Para1' and
            nodes[0]['source_page_start'] == nodes[0]['source_page_end'] == 125 and
            nodes[0]['section_path'][-1:] == ['Article 19 Peer reviews'] and
            [e['target'] for e in inst['structural_edges'] if e['source'] == nodes[0]['id']] ==
            ['heading-article-19'], 'NIS2: missing, ambiguous or displaced paragraph')
    return nodes[0]


def first_admission_sources(r):
    """Additional evidence by notice CELEX, never a document/issue/admission key."""
    require(r.get('source_sha256') != NIS_HASH and r.get('official_url') != NIS_URL,
            'NIS2: notice is not an instrument')
    if r['document_key'] != NIS_KEY:
        return {}
    path, pin = XHTML['32022L2555']
    inst = r['instrument']
    meta = inst['metadata']
    require((r['official_url'], r['source_sha256']) == (CELLAR + path, pin) and
            (meta['document_key'], meta['celex'], meta['akn4eu_frbr_language'], meta['document_date'],
             meta['publication_date'], meta['akn4eu_document_name']) ==
            (NIS_KEY, '32022L2555', 'en', '2022-12-14', '2022-12-27', 'DIR'), 'NIS2: original identity')
    records = meta['source_attributions']['records']
    nis_reading(records, _nis_node(inst))
    return {NIS_NOTICE: records[1]}


def prepare_nis_first_reading(source, oj_bytes, notice_bytes, verified_on):
    """Produce a NEW source-stage copy before mapping. Never edit a signed member or its evidence."""
    from copy import deepcopy
    fields(source, 'document_key official_url source_sha256 metadata nodes headings structural_edges',
           'NIS2: unmapped extraction only')
    require(source['document_key'] == NIS_KEY and hashlib.sha256(oj_bytes).hexdigest() == XHTML['32022L2555'][1]
            and hashlib.sha256(notice_bytes).hexdigest() == NIS_HASH, 'NIS2: manifestation bytes')
    result = deepcopy(source)
    node = _nis_node(result)
    ledger = result['metadata']['source_attributions']
    require(len(ledger['records']) == 1 and ledger['records'][0]['official_url'] == source['official_url'] and
            ledger['records'][0]['source_sha256'] == source['source_sha256'] and node['text_sha256'] == NIS_ORIGINAL
            and all(n['outbound_relations'] == n['inbound_relations'] == []
                    for n in result['nodes'] + result['headings']), 'NIS2: stale or mapped input')
    ledger['records'] = _nis_records(node['text'], verified_on)
    node['text'] = node['text'][:32] + 'by' + node['text'][34:]
    node['text_sha256'] = sha(node['text'])
    first_admission_sources(dict(result, instrument=result))
    return result


def manifestation_identity(meta, src, witness):
    """Commit the public edition to the private records without disclosing them."""
    identity = {k:meta[k] for k in ('document_key', 'celex', 'document', 'document_date', 'publication_date',
                'akn4eu_frbr_language', 'akn4eu_document_name', 'akn4eu_root_element', 'akn4eu_frbrprescriptive')}
    return digest([identity, {k:v for k,v in src.items() if k != 'manifestation'},
                   {k:v for k,v in witness.items() if k != 'identity_sha256'}])


def _bind_manifestation(r, media):
    # Also executed by the isolated publisher. No private imports or state.
    try:
        key = r['document_key']
        code, lang = expression(key)
        official(key, r['official_url'])
        meta = r['instrument']['metadata']
        ledger = meta['source_attributions']
        fields(ledger, 'schema records', 'manifestation ledger')
        require(ledger['schema'] == 'eu-legal-to-json/source-attribution@1.0'
                and len(array(ledger['records'], 'manifestation')) == 1, 'manifestation ledger')
        src = ledger['records'][0]
        statute = federal(key)
        fields(src, 'id provider official_url source_sha256 verified_on notice manifestation' +
               (' consolidation' if statute else ''), 'official source')
        require(meta['document_key'] == key and meta['celex'] == code
                and lang == meta['akn4eu_frbr_language'] == ('de' if statute else 'en')
                and src['id'] == 'official' and src['provider'] == (BMJ if statute else 'European Union')
                and src['official_url'] == r['official_url'] and src['source_sha256'] == r['source_sha256'],
                'manifestation identity')
        adopted, published, verified = date(meta['document_date']), _published(meta), date(src['verified_on'])
        require(adopted <= verified and (published is None or adopted <= published <= verified),
                'manifestation dates')
        prose(meta['document'], 'document')
        prose(src['notice'], 'attribution notice')
        if statute:
            _consolidation(meta, src, statute)
        elif code is None:
            require(meta['akn4eu_root_element'] == 'doc' and meta['akn4eu_document_name'] == 'COMMUNIC'
                    and meta['akn4eu_frbrprescriptive'] is False
                    and date(meta['document_date']).year == int(_COMMISSION.fullmatch(key)[1]),
                    'final PDF metadata')
        else:
            guide = code.startswith('5')
            require(published >= dt.date(2023, 10, 1) and published.year == int(code[1:5])
                    and meta['akn4eu_root_element'] == ('doc' if guide else 'act')
                    and meta['akn4eu_frbrprescriptive'] is (not guide)
                    and meta['akn4eu_document_name'] in (('NOTICE', 'COMMUNIC') if guide else ACT_TYPES[code[5]]),
                    'OJ metadata')
        witness = src['manifestation']
        fields(witness, 'schema media_type size text_sha256 records_sha256 identity_sha256', 'manifestation')
        require(witness['schema'] == 'akn4eu/manifestation@1' and witness['media_type'] == media
                and type(witness['size']) is int and 0 < witness['size'] <= 128_000_000,
                'manifestation media or size')
        checks = [r['source_sha256'], witness['text_sha256'], witness['records_sha256']]
        for h in checks:
            check_sha(h, 'manifestation digest')
        require(len(set(checks)) == len(checks) and witness['identity_sha256'] == manifestation_identity(meta, src, witness),
                'manifestation commitment')
    except (TypeError, KeyError, AttributeError, IndexError) as exc:
        raise ValueError('malformed manifestation') from exc


BMJ = 'Federal Ministry of Justice and Consumer Protection and Federal Office of Justice, Germany'


def _consolidation(meta, src, statute):
    """Bind the wording to the act, to the build of the service and to the day on which it was in force."""
    slug, day = statute
    number, _, issued, promulgated, gazette = FEDERAL[slug]
    record = src['consolidation']
    fields(record, 'document_number build_date in_force_on promulgation status', 'consolidation')
    require((record['document_number'], record['in_force_on'], record['promulgation']) == (number, day, gazette)
            and (meta['document_date'], meta['publication_date']) == (issued, promulgated), 'statute identity')
    require(date(promulgated) <= date(record['build_date']) <= date(day) <= date(src['verified_on']), 'statute dates')
    prose(record['status'], 'consolidation status')
    require(meta['akn4eu_root_element'] == 'act' and meta['akn4eu_document_name'] == 'FEDERAL_STATUTE'
            and meta['akn4eu_frbrprescriptive'] is True, 'statute metadata')


def _published(meta):
    # The date printed on Commission guidance is not its first publication.
    if meta['publication_date'] is None:
        require(commission(meta['document_key']), 'missing publication date')
        return None
    return date(meta['publication_date'])


def validate_attributions(r):
    key, meta = r['document_key'], r['instrument']['metadata']
    published = _published(meta)
    ledger = meta['source_attributions']
    fields(ledger, 'schema records', 'attributions')
    require(ledger['schema'] == 'eu-legal-to-json/source-attribution@1.0', 'attribution schema')
    extra = first_admission_sources(r)
    require(len(array(ledger['records'], 'attributions')) == 1 + len(extra), 'source attribution')
    src = ledger['records'][0]
    _act_edition(key, meta)
    media = ('application/pdf' if commission(key) and key not in FINAL_GUIDANCE
             else _oj_media(key, r['official_url']))
    if media:
        _bind_manifestation(r, media)
    else:
        fields(src, 'id provider official_url source_sha256 verified_on notice', 'attribution')
    provider = 'European Union Agency for Cybersecurity' if key == ENISA else BMJ if federal(key) else 'European Union'
    require(src['id'] == 'official' and src['provider'] == provider and src['official_url'] == r['official_url']
            and src['source_sha256'] == r['source_sha256'] and date(src['verified_on']) >= date(meta['document_date'])
            and (published is None or date(src['verified_on']) >= published), 'source attribution')
    prose(src['notice'], 'attribution notice')


def metadata(r, *, draft=False):
    bind_pdf_source(r['document_key'], r['official_url'], r['source_sha256'])
    inst, key = r['instrument'], r['document_key']
    celex, lang = expression(key)
    statute = federal(key)
    guide = not statute and (celex is None or celex.startswith('5'))
    if statute:
        names = ('FEDERAL_STATUTE',)
    elif celex is None:
        names = ('REPORT',) if key == ENISA else ('COMMUNIC',)
    else:
        names = ('NOTICE', 'COMMUNIC') if guide else ACT_TYPES[celex[5]]
    fields(inst, 'schema contract_profile producer ontology target_schema_contract metadata nodes headings '
           'structural_edges case_law canonical_edges intentional_absences' + ('' if draft else ' qa_lineage'), 'instrument')
    require(inst['schema'] == 'akn4eu/legal-mapping@1.0.0' and inst['contract_profile'] == 'native_full', 'profile')
    prod = inst['producer']
    fields(prod, 'name version', 'producer')
    require(prod['name'] == 'eu-legal-to-json' and re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+', prod['version']), 'producer version')
    meta = inst['metadata']
    fields(meta, 'document celex document_key document_date publication_date akn4eu_frbr_language '
           'akn4eu_frbrprescriptive akn4eu_root_element akn4eu_document_name producer_version ontology_version '
           'target_schema_contract_version consistency_check source_attributions case_law_research', 'metadata')
    require(meta['producer_version'] == prod['version'], 'producer version')
    for typ, version in [('ontology','aura-legal-ontology@1.3.0-review-integrated'), ('target_schema_contract','0.2.0')]:
        require(inst[typ] == {'version': version} and meta[typ+'_version'] == version, typ + ' version')
    require(meta['consistency_check'] == dict.fromkeys(GATES, 'pass'), 'consistency')
    prose(meta['document'], 'document')
    require(meta['celex'] == celex and meta['document_key'] == key and meta['akn4eu_frbr_language'] == lang
            and meta['akn4eu_root_element'] == ('doc' if guide else 'act') and meta['akn4eu_document_name'] in
            names, 'source identity')
    require(meta['akn4eu_frbrprescriptive'] is (not guide), 'prescriptive')
    published = _published(meta)
    adopted = date(meta['document_date'])
    require(published is None or adopted <= published, 'chronology')
    if celex is None:  # the dates of a statute are bound with its manifestation
        if key in FINAL_GUIDANCE:
            require(meta['document_date'] == FINAL_GUIDANCE[key][2] and
                    (key != ENISA or meta['publication_date'] == meta['document_date']), 'final guidance date')
    elif '(' in celex:
        require(published == issue_date(celex), 'publication date')
    elif celex.startswith('5'):
        require(published >= dt.date(2023, 10, 1) and published.year == int(celex[1:5]), 'publication date')
    elif celex.startswith('0'):
        require(published.isoformat().replace('-', '') == celex[-8:], 'edition date')
    validate_attributions(r)
    audit = meta['case_law_research']
    fields(audit, 'cutoff_date non_exhaustive result', 'case law')
    require(audit['non_exhaustive'] is True and date(audit['cutoff_date']) >= date(meta['document_date']), 'case law audit')
    prose(audit['result'], 'case law audit')
    return guide


UNNUMBERED = r'guidance-unnumbered-(?:(?!000)[0-9]{3}|[1-9][0-9]{3,})'


def inventory(r, *, draft=False):
    guide = metadata(r, draft=draft)
    inst, key = r['instrument'], r['document_key']
    statute = federal(key)
    require(not statute or not inst['case_law'], 'judgments on a statute need their own profile')
    ids = FEDERAL_IDS if statute else NODE_IDS
    place = 'norm_number segments applicability' if statute else 'source_page_start source_page_end'
    nodes, decisions_seen = {}, set()
    for group in ('nodes', 'headings', 'case_law'):
        for node in array(inst[group], group, group == 'nodes'):
            point = guide and group == 'nodes'
            fields(node, 'id type canonical_ref text text_sha256 locator section_path outbound_relations '
                   'inbound_relations ' + place +
                   (' semantic_type guidance_point_number' if point else ' decision' if group == 'case_law' else ''), 'node')
            local, kind = node['id'], node['type']
            require(local not in nodes, 'duplicate node')
            require(node['canonical_ref'] == key+'/'+local, 'node expression')
            if group == 'case_law':
                judgment(node, decisions_seen, inst['metadata'])
            elif point:
                n = node['guidance_point_number']
                require(node['semantic_type'] == 'guidance_point', 'guidance point')
                if n is None:
                    require((kind == 'article_paragraph' and re.fullmatch(UNNUMBERED, local)) or
                            (kind == 'annex_point' and re.fullmatch(NODE_IDS[kind], local)), 'guidance unit')
                else:
                    require(kind == 'article_paragraph' and type(n) is int and n > 0
                            and local == f'guidance-point-{n:03d}', 'guidance point')
            else:
                require(kind in ids and re.fullmatch(ids[kind], local)
                        and (group == 'headings') == (kind == 'heading'), 'node type')
            text = node['text']
            require(type(text) is str and text.strip() and node['text_sha256'] == sha(text), 'node text')
            if statute:
                _statute_unit(key, node)
            else:
                a, b = node['source_page_start'], node['source_page_end']
                require(type(a) is type(b) is int and 1 <= a <= b, 'node page')
            prose(node['locator'], 'locator')
            strings(node['section_path'], 'section path')
            nodes[local] = node
    if statute:
        _one_norm_per_number(nodes)
        require(not any(f'{local}-{name}' in nodes for local, node in nodes.items()
                        for name in segments(node['text'], node['segments'])), 'address used twice')
    parents = {}
    for e in array(inst['structural_edges'], 'structure'):
        fields(e, 'source target relation reasoning', 'structure')
        s, t = e['source'], e['target']
        require(e['relation'] == 'part_of' and s in nodes and t in nodes and s not in parents
                and nodes[s]['type'] != 'judicial_decision' and (nodes[t]['type'] == 'heading' or
                nodes[t]['type'] == nodes[s]['type'] == 'annex_point'), 'structure')
        prose(e['reasoning'], 'structure reasoning')
        parents[s] = t
    for local in parents:
        seen = set()
        while local in parents:
            require(local not in seen, 'structure cycle')
            seen.add(local)
            local = parents[local]
    edges = array(inst['canonical_edges'], 'canonical edges', True)
    accounted = {e['source'] for e in edges}
    for item in array(inst['intentional_absences'], 'absence'):
        fields(item, 'source reasoning', 'absence')
        require(item['source'] in nodes and 'decision' not in nodes[item['source']], 'absence source')
        require(item['source'] not in accounted, 'absence overlap')
        prose(item['reasoning'], 'absence reasoning')
        accounted.add(item['source'])
    require(accounted == {k for k, v in nodes.items() if v['type'] != 'heading'}, 'absence coverage')
    return nodes


def _statute_unit(key, node):
    """Official norm number, usual citation and the addresses below the unit."""
    local, number = node['id'], node['norm_number']
    require(type(number) is str and re.fullmatch(FEDERAL[federal(key)[0]][0] + r'(?:BJN[EG][0-9]{9})?', number),
            'norm number')
    require(type(node['segments']) is str, 'segment syntax')
    segments(node['text'], node['segments'])
    # A transitional rule can keep an earlier wording in force. The reader must see that with the text.
    # It names the day of the wording, so that it stays true when the law moves on.
    note = node['applicability']
    require(note == '' or prose(note, 'applicability') and re.match(f'As of {federal(key)[1]}: \\S', note), 'applicability')
    if node['type'] == 'heading':
        require(not node['segments'], 'heading segments')
        return
    serial = re.search('-ne([0-9]{4})', local)
    title = ' [' + re.sub(r'^§ \S+ ', '', node['section_path'][-1]) + ']' if serial else ''
    require(node['locator'] == cite(key, local) + title and
            (not serial or number[-9:-5] == serial[1]), 'statute citation')


def _one_norm_per_number(nodes):
    """Two norms can be in force under one section number. Neither may take the plain address."""
    norms, numbers = {}, {}
    for local, node in nodes.items():
        m = re.match(rf'(par-{_NO})(-ne[0-9]{{4}})?(?=-|$)', local)
        if m:
            norms.setdefault(m[1], {}).setdefault(m[2], set()).add(node['norm_number'])
            require(numbers.setdefault(node['norm_number'], m[0]) == m[0], 'one norm under two section numbers')
            require(local != m[0] or not any(x.startswith(m[0] + '-abs-') for x in nodes), 'section and its subsections')
    for by_serial in norms.values():
        require(all(len(n) == 1 for n in by_serial.values()) and (None not in by_serial or len(by_serial) == 1),
                'two norms under one section number')


LOCAL_RULES = {
    'recital_to_provision': ('recital', 'article_paragraph', 'applies_to concretizes defines provides_guidance_for refines restricts'),
    'recital_to_annex': ('recital', 'annex_point', 'concretizes defines provides_guidance_for refines'),
    'recital_to_recital': ('recital', 'recital', 'builds_on complements contrasts_with elaborates_on provides_context_for qualifies'),
    'provision_to_provision': ('article_paragraph', 'article_paragraph', 'depends_on excludes qualifies references'),
    'annex_to_provision': ('annex_point', 'article_paragraph', 'gives_effect_to'),
}


def identifier(value):
    require(type(value) is str and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.:-]{0,255}', value), 'identifier')
    return value


def check_quote(anchor, quote, text):
    require(type(quote) is str and any(c.isalnum() for c in quote)
            and sha(quote) == anchor['quote_sha256'], 'quote hash')
    a, b = anchor['char_start'], anchor['char_end']
    require(type(a) is type(b) is int and 0 <= a < b <= len(text) and text[a:b] == quote, 'quote offsets')


def direction(e, s, t, symmetric):
    require(e['directionality'] == ('symmetric' if symmetric else 'directed') and (not symmetric or s < t), 'direction')


def reasons(edges):
    unique, samples, sources = set(), {}, set()
    for e in edges:
        text = ' '.join(prose(e['reasoning'], 'reasoning').lower().split())
        require(text not in unique, 'duplicate reasoning')
        unique.add(text)
        for side in ('source','target'):
            local = e[side] if type(e[side]) is str else e[side]['canonical_ref']
            if side == 'source':
                src = local
                sources.add(src)
            text = text.replace(local.lower(), '<'+side+'>')
        pattern = re.sub(r'\b(?:article|art\.?|recital|annex|point|part)\s*[ivxlcdm\d().-]+', '<unit>', text)
        pattern = re.sub(r'\b\d+(?:[().-]\d+)*\b', '<n>', pattern)
        samples.setdefault(pattern, set()).add(src)
    require(all(len(s) <= max(2, len(sources) * 3 // 10) for s in samples.values()), 'reasoning template')


def local_semantics(e, source, target):
    s, t = source['type'], target['type']
    family, relation = e['family'], e['relation']
    if family == 'judicial_to_legislation':
        require(s == 'judicial_decision' and t in ('article_paragraph','annex_point','recital')
                and relation in INVERSE, 'judicial family')
        require(e['scope'] == 'inter_document', 'judicial scope')
        require(e['assertion_mode'] == 'judicial', 'judicial mode')
        require(e['directionality'] == 'directed', 'judicial direction')
        if relation in ('applies','reviews_validity_of'):
            require(t != 'recital' and 'guidance_point_number' not in target, 'operative target')
        if relation == 'reviews_validity_of':
            require(source['decision']['court'] in ('C', 'T'), 'EU validity jurisdiction')
            require(e.get('validity_outcome') in ('valid','invalid','partially_invalid'), 'validity outcome')
        require(e['legal_effect'] == ('none_asserted' if relation == 'references' else 'interpretive'), 'judicial effect')
        return
    require(family in LOCAL_RULES, 'family')
    left, right, kinds = LOCAL_RULES[family]
    require((s, t) == (left, right) and relation in kinds.split(), 'family')
    require(e['scope'] == 'intra_expression', 'scope')
    if s == 'recital' and t != 'recital':
        mode, effect = 'explicit_recital', 'interpretive'
    elif relation in ('gives_effect_to', 'references'):
        mode = 'explicit_normative'
        effect = 'none_asserted' if 'guidance_point_number' in source else 'binding'
    else:
        mode, effect = 'analytical', 'none_asserted'
    require(e['assertion_mode'] == mode, 'assertion mode')
    require(e['legal_effect'] == effect, 'legal effect')
    direction(e, source['canonical_ref'], target['canonical_ref'], relation == 'contrasts_with')


def native_attribution(anchor, node):
    attribution = node['id'] if 'decision' in node else 'official'
    if node['canonical_ref'] == NIS_UNIT and anchor['char_start'] < 34 and anchor['char_end'] > 32:
        attribution = 'official-r04'  # Joint reading, not the original alone.
    require(anchor['source_attribution_id'] == attribution, 'attribution')


def native_edges(inst, nodes):
    ids, tuples = set(), set()
    expected = {(local, side): [] for local in nodes for side in ('outbound_relations', 'inbound_relations')}
    for e in inst['canonical_edges']:
        fields(e, 'edge_id source target source_type target_type source_canonical_ref target_canonical_ref '
               'source_quote target_quote relation family scope assertion_mode confidence directionality legal_effect '
               'status reasoning evidence_anchors content_sha256' + (' validity_outcome' if e.get('relation') ==
               'reviews_validity_of' else ''), 'native edge validity fields')
        eid, s, t = identifier(e['edge_id']), e['source'], e['target']
        require(eid not in ids, 'duplicate identifier')
        ids.add(eid)
        semantic = (s, t, e['relation'])
        require(s != t and semantic not in tuples, 'semantic tuple')
        tuples.add(semantic)
        require(e['content_sha256'] == digest(e, 'content_sha256'), 'content digest')
        require(e['confidence'] == 'high' and e['status'] == 'accepted', 'accepted high only')
        anchors = array(e['evidence_anchors'], 'anchors')
        require(len(anchors) == 2, 'anchor count')
        for side, a in zip(('source','target'), anchors):
            n = nodes.get(e[side])
            require(n and n['canonical_ref'] == e[side+'_canonical_ref'] and n['type'] == e[side+'_type'], 'endpoint')
            fields(a, 'role node_id canonical_ref quote_verbatim quote_sha256 char_start char_end source_pinpoint source_attribution_id', 'anchor')
            require(a['role'] == side, 'anchor role')
            require(a['node_id'] == n['id'] and a['canonical_ref'] == n['canonical_ref'] and
                    a['source_pinpoint'] == n['locator'], 'anchor binding')
            native_attribution(a, n)
            require(a['quote_verbatim'] == e[side+'_quote'], 'quote')
            check_quote(a, e[side+'_quote'], n['text'])
        local_semantics(e, nodes[s], nodes[t])
        expected[s, 'outbound_relations'].append(e)
        view = e
        if e['family'] == 'judicial_to_legislation':
            view = {**e, 'relation':INVERSE[e['relation']], 'canonical_relation':e['relation']}
        expected[t, 'inbound_relations'].append(view)
    for (local, side), projections in expected.items():
        require(digest(nodes[local][side]) == digest(projections), 'projection')
    reasons(inst['canonical_edges'])


FAMILIES = {
    'formal': 'explicitly_references amends repeals implements delegated_under has_legal_basis_in',
    'coordination': ('deems_compliance_with applies_procedure_of derogates_from '
                     'assigns_authority_designated_under makes_eligible_for references_with_role'),
    'analytical': ('scope_overlaps_with requirement_corresponds_to complements co_applies_with '
                   'control_evidence_relevant_to potentially_conflicts_with'),
    'terminological': 'concept_maps_to broader_than narrower_than partially_overlaps_with not_equivalent_to',
    # Statute to directive; statute to regulation: mandate carried out or supplemented, option used.
    'national': 'transposes implements_regulation exercises_opening_clause',
}
SYMMETRIC = {'scope_overlaps_with', 'requirement_corresponds_to', 'co_applies_with',
             'potentially_conflicts_with', 'partially_overlaps_with', 'not_equivalent_to'}
REFERENCE_ROLES = ('scope_condition classification_condition evidence_requirement procedure '
                   'complementary_assessment definition authority exception_condition').split()
DISCLAIMER = 'No compliance, equivalence, displacement or priority is asserted.'
NATIONAL_DISCLAIMER = 'No complete or correct transposition, implementation or use of an opening clause is asserted.'
COMPARISONS = ('analytical', 'terminological', 'national')


def work(doc):
    if doc == LEGACY_GUIDE:
        return CRA_OJ
    if doc in FINAL_GUIDANCE or commission(doc):
        return doc.split('@')[0]
    if federal(doc):
        return doc.split('@')[0]
    code = expression(doc)[0]
    return '3'+code[1:].split('-')[0] if code[0] == '0' else code


def endpoint(ep, registry, texts):
    fields(ep, 'document_key canonical_ref', 'endpoint')
    doc, ref = ep['document_key'], ep['canonical_ref']
    require(doc in registry and ref.startswith(doc+'/') and ref in texts and texts[ref].strip(), 'endpoint')
    local = ref.split('/', 1)[1]
    guide = doc == LEGACY_GUIDE or doc in FINAL_GUIDANCE or commission(doc) or doc.startswith('celex:5')
    if guide:
        require(re.fullmatch('guidance-point-[0-9]+', local) or re.fullmatch(UNNUMBERED, local) or
                re.fullmatch(NODE_IDS['annex_point'], local), 'guidance endpoint')
        return 'guidance'
    if federal(doc):
        for kind in ('article_paragraph', 'annex_point'):
            if re.fullmatch(FEDERAL_IDS[kind], local):
                return kind
        raise ValueError('unsupported endpoint type')
    for kind in ('article_paragraph','recital','annex_point'):
        if re.fullmatch(NODE_IDS[kind], local):
            return kind
    # Also accept these historical spellings, only if the literal unit was resolved above.
    if re.fullmatch('recital-R[0-9]+', local):
        return 'recital'
    if re.fullmatch('article-(?:Art[0-9]+-UN[0-9]+|[0-9]+-paragraph-[0-9]+)', local):
        return 'article_paragraph'
    if local in ('act', 'preamble-legal-basis'):
        return local
    if ref=='celex:32024R2690@oj:eng/preamble-citation-2' and sha(texts[ref])=='e01c5bfde008fa55d4a0358137db9fad49d57a293c75986823e63b89dad0515e':
        return 'preamble-legal-basis'
    raise ValueError('unsupported endpoint type')


def cross_anchor(a, ep, role, texts, locators):
    fields(a, 'document_key canonical_ref anchor_role quote locator char_start char_end quote_sha256 node_text_sha256', 'cross anchor')
    ref = ep['canonical_ref']
    require(a['canonical_ref'] == ref and a['document_key'] == ep['document_key'], 'anchor endpoint')
    require(a['anchor_role'] == role, 'anchor role')
    require(ref not in locators or a['locator'] == locators[ref], 'anchor locator')
    prose(a['locator'], 'anchor locator')
    require(a['node_text_sha256'] == sha(texts[ref]), 'anchor text')
    check_quote(a, a['quote'], texts[ref])


def cross_semantics(e, source_kind, target_kind, *, draft=False):
    family, relation = e['relation_family'], e['relation']
    require(family in FAMILIES and relation in FAMILIES[family].split(), 'cross family')
    comparison = family in COMPARISONS
    left, right = (federal(e[k]['document_key']) for k in ('source', 'target'))
    if family == 'national':
        act = None if right else expression(e['target']['document_key'])[0]
        require(left and act and target_kind in ('article_paragraph', 'annex_point') and
                act[5] == ('L' if relation == 'transposes' else 'R'), 'national measure')
    elif left and not right:  # an EU formality does not describe a national measure
        require(relation not in ('implements', 'delegated_under', 'has_legal_basis_in', 'amends', 'repeals'),
                'national measure')
    elif right and not left:
        require(comparison, 'EU reference to a national statute')
    extra = ''
    if comparison:
        extra = (' bridge_proposition comparison_dimensions counterevidence_search residual_differences '
                 'no_legal_effect_disclaimer')
    if relation == 'references_with_role':
        extra = ' reference_role'
        require(e.get('reference_role') in REFERENCE_ROLES, 'reference role')
    fields(e, 'edge_id source target relation relation_family scope confidence directionality assertion_mode '
           'legal_effect reasoning qualifiers evidence' + ('' if draft else ' review') + extra, 'cross edge')
    if not draft:
        require(e['review'] == {'status':'accepted','independent_qa_rounds':2}, 'review')
    require(e['confidence'] == 'high', 'confidence')
    require(e['scope'] == 'inter_document', 'scope')
    direction(e, e['source']['canonical_ref'], e['target']['canonical_ref'], relation in SYMMETRIC)
    q = e['qualifiers']
    fields(q, 'conditions exceptions residual_requirements', 'qualifiers')
    for values in q.values():
        strings(values, 'qualifiers')
    require(source_kind != 'act' and target_kind != 'preamble-legal-basis', 'non-operative endpoint')
    if target_kind == 'act':
        require(family == 'formal', 'act-level target')
    if source_kind == 'preamble-legal-basis':
        require(relation == 'has_legal_basis_in' and target_kind not in ('guidance','recital'), 'formal source')
    if comparison:
        prose(e['bridge_proposition'], 'bridge')
        strings(e['comparison_dimensions'], 'dimensions', True)
        prose(e['counterevidence_search'], 'counterevidence')
        strings(e['residual_differences'], 'residual differences', True)
        require(e['no_legal_effect_disclaimer'] == (NATIONAL_DISCLAIMER if family == 'national' else DISCLAIMER),
                'disclaimer')
        mode, effect = 'analytical', 'none_asserted'
        roles = 'analytical_source', 'analytical_target'
    else:
        if source_kind == 'preamble-legal-basis':
            mode, effect, role = 'formal_metadata', 'binding', 'formal_source'
        elif source_kind == 'guidance':
            mode, effect, role = 'formal_metadata', 'interpretive', 'guidance_source'
            require(relation in ('explicitly_references', 'references_with_role', 'has_legal_basis_in'), 'guidance relation')
        elif source_kind == 'recital':
            mode, effect, role = 'explicit_recital', 'interpretive', 'explicit_source'
            require(relation in ('explicitly_references', 'references_with_role'), 'recital relation')
        else:
            mode, effect, role = 'explicit_normative', 'binding', 'operative_source'
            if target_kind in ('guidance', 'recital'):
                require(relation in ('explicitly_references','references_with_role'), 'non-operative target')
                effect = 'interpretive'
        roles = role, 'referenced_target'
    require(e['assertion_mode'] == mode, 'assertion mode')
    require(e['legal_effect'] == effect, 'legal effect')
    return roles


def cross_edges(r, registry, known, nodes, *, draft=False):
    key, cross = r['document_key'], r['cross']
    fields(cross, 'edges pairs unresolved rejected' + ('' if draft else ' reviews'), 'cross')
    for k in cross:
        array(cross[k], 'cross '+k)
    docs = set(registry) | {key}
    locators = {n['canonical_ref']: n['locator'] for n in nodes.values() if n['type'] not in ('heading','judicial_decision')}
    texts = {**known, **{n['canonical_ref']:n['text'] for n in nodes.values() if n['canonical_ref'] in locators}}
    tuples, ids = set(), set()
    for e in cross['edges']:
        src, dst = e['source'], e['target']
        s, t = endpoint(src, docs, texts), endpoint(dst, docs, texts)
        left, right = src['document_key'], dst['document_key']
        require(key in (left,right) and work(left) != work(right), 'cross endpoint pair')
        if src['canonical_ref']=='celex:32024R2690@oj:eng/preamble-citation-2':
            require(right=='celex:32022L2555@oj:eng' and dst['canonical_ref'].split('/')[-1] in ('article-Art21-Para5','article-Art23-Para11'),'wrong enabling provision')
        require(identifier(e['edge_id']) not in ids, 'duplicate cross identifier')
        ids.add(e['edge_id'])
        roles = cross_semantics(e, s, t, draft=draft)
        x, y = src['canonical_ref'], dst['canonical_ref']
        kind = e['relation']
        if kind == 'narrower_than':
            x, y, kind = y, x, 'broader_than'
        semantic = (x, y, kind, e.get('reference_role'))
        require(semantic not in tuples, 'duplicate cross tuple')
        tuples.add(semantic)
        evidence = array(e['evidence'], 'anchors')
        require(len(evidence) == (3 if s == 'guidance' else 2), 'anchor count or source status')
        for a, ep, role in zip(evidence[:2], (src,dst), roles):
            cross_anchor(a, ep, role, texts, locators)
        if s == 'guidance':
            a = evidence[2]
            status = {'document_key':left,'canonical_ref':a['canonical_ref']}
            endpoint(status, docs, texts)
            cross_anchor(a, status, 'source_status', texts, locators)
    reasons(cross['edges'])
    cross_audit(cross, key, docs, texts, locators, ids)


LANES = ('explicit_forward','explicit_reverse','implicit','terminological')


def same_ids(values, expected, context):
    require(type(values) is list and all(type(i) is str for i in values) and
            len(values) == len(expected) and set(values) == set(expected), context + ' IDs')


def cross_audit(cross, key, docs, texts, locators, ids):
    expected = {tuple(sorted((key, other))): {k: [] for k in ('accepted','unresolved','rejected', *LANES)}
                for other in docs - {key}}
    for e in cross['edges']:
        left, right = e['source']['document_key'], e['target']['document_key']
        pair = expected[tuple(sorted((left, right)))]
        lane = {'analytical':'implicit','national':'implicit','terminological':'terminological'}.get(
            e['relation_family'], 'explicit_forward' if left < right else 'explicit_reverse')
        pair['accepted'].append(e['edge_id'])
        pair[lane].append(e['edge_id'])
    for name in ('unresolved','rejected'):
        for item in cross[name]:
            unresolved = name == 'unresolved'
            fields(item, 'source disposition reasoning evidence ' +
                   ('unresolved_id target_document_key target_locator' if unresolved else 'rejected_id target'), name)
            ident = identifier(item[name+'_id'])
            require(ident not in ids, 'duplicate cross identifier')
            ids.add(ident)
            prose(item['reasoning'], name+' reasoning')
            src = item['source']
            kind = endpoint(src, docs, texts)
            left = src['document_key']
            ev = array(item['evidence'], name+' evidence')
            require(len(ev) == (1 if unresolved else 2), name+' evidence count')
            require(kind != 'act', 'non-operative audit endpoint')
            role = {'guidance':'guidance_source','recital':'explicit_source',
                    'preamble-legal-basis':'formal_source'}.get(kind, 'operative_source')
            analytical = ev[0]['anchor_role'] == 'analytical_source'
            cross_anchor(ev[0], src, 'analytical_source' if analytical else role, texts, locators)
            if unresolved:
                right = item['target_document_key']
                prose(item['target_locator'], 'target locator')
                if right not in docs:
                    other = _STATUTE.fullmatch(right)  # a statute cites others in their current wording: no edition
                    if federal(key) and other:
                        require(other[1] not in FEDERAL and not other[2], 'outside statute')
                    else:
                        expression(right)
                    require(left == key and item['disposition'] == 'outside_corpus', 'outside disposition')
                    continue
                require(item['disposition'] in ('target_unit_absent','target_ambiguous','identity_unproven'), 'disposition')
            else:
                require(item['disposition'] == 'rejected', 'disposition')
                dst = item['target']
                endpoint(dst, docs, texts)
                right = dst['document_key']
                cross_anchor(ev[1], dst, 'analytical_target' if analytical else 'referenced_target', texts, locators)
            pair = tuple(sorted((left, right)))
            require(pair in expected, name+' pair')
            expected[pair][name].append(ident)
    observed = set()
    for row in cross['pairs']:
        fields(row, 'document_pair status accepted_edge_ids unresolved_ids rejected_ids ' + ' '.join(LANES), 'pair')
        pair = tuple(array(row['document_pair'], 'pair'))
        require(pair in expected, 'unknown or noncanonical pair')
        require(pair not in observed, 'duplicate pair')
        observed.add(pair)
        wanted = expected[pair]
        for name in ('accepted','unresolved','rejected'):
            same_ids(row['accepted_edge_ids' if name == 'accepted' else name+'_ids'], wanted[name], name)
        for lane in LANES:
            fields(row[lane], 'edge_ids finding', lane)
            prose(row[lane]['finding'], lane+' finding')
            same_ids(row[lane]['edge_ids'], wanted[lane], lane)
        status = ('relations_emitted' if wanted['accepted'] else 'withheld' if wanted['unresolved'] or
                  wanted['rejected'] else 'bounded_zero')
        require(row['status'] == status, 'pair status')
    require(observed == expected.keys(), 'pair coverage')


CHECKS = {
    'instrument':'official_units structure case_law attribution projections absences evidence reasoning',
    'aggregate':('predecessor integrated_selection both_directions footnotes all_units zero_pairs '
                 'implicit terminological inherited_gaps rejected outside_corpus omissions'),
}


def _row_subjects(cross):
    verdicts = {'edges':'accepted','pairs':'assessed','unresolved':'withheld','rejected':'rejected'}
    return {f'/cross/{group}/{i}': (digest(row), verdict)
            for group, verdict in verdicts.items() for i, row in enumerate(cross[group])}


def decisions(cross, rounds):
    expected = _row_subjects(cross)
    observed = [{}, {}]
    for record in cross['reviews']:
        fields(record, 'subject row_sha256 decision round reviewer reasoning', 'decision')
        n, subject = record['round'], record['subject']
        require(type(n) is int and n in (1,2), 'review round')
        require(record['reviewer'] == rounds[n-1]['reviewer'], 'reviewer')
        require(subject in expected, 'subject')
        require(subject not in observed[n-1], 'duplicate decision')
        observed[n-1][subject] = record
        checksum, verdict = expected[subject]
        require(checksum == record['row_sha256'], 'reviewed row')
        require(verdict == record['decision'], 'decision')
        prose(record['reasoning'], 'review reasoning')
    require(all(g.keys() == expected.keys() for g in observed), 'review coverage')
    for group, report in zip(observed, rounds):
        require(digest(list(group.values())) == report['reviews_sha256'], 'reviews digest')


def verify_qa(r):
    qa, inst, cross = r['qa'], r['instrument'], r['cross']
    fields(qa, 'author instrument aggregate', 'qa')
    actors = set()
    for scope in CHECKS:
        require(len(array(qa[scope], 'rounds')) == 2, 'rounds')
    for who in [qa['author']] + [q['reviewer'] for scope in CHECKS for q in qa[scope]]:
        require(re.fullmatch('[a-z][a-z0-9-]{1,63}', who) and who not in actors, 'independent actors')
        actors.add(who)
    for scope, checks in CHECKS.items():
        if scope == 'instrument':
            target = digest(inst, 'qa_lineage')
        else:
            # Avoid any circular hash: row reviews commit separately via each report.
            target = digest({**r, 'cross':{**cross,'reviews':[]}}, 'operation_id', 'qa')
        previous = None
        for number, report in enumerate(qa[scope], 1):
            fields(report, 'round reviewer subject_sha256 previous_sha256 reviews_sha256 outcome checks report', 'QA')
            require(type(report['round']) is int and report['round'] == number, 'QA round')
            require(report['outcome'] == 'pass', 'QA outcome')
            require(report['checks'] == dict.fromkeys(checks.split(),'pass'), 'QA checks')
            prose(report['report'], 'QA report')
            require(report['previous_sha256'] == previous, 'previous report')
            require(report['subject_sha256'] == target, 'QA subject')
            if scope == 'instrument':
                require(report['reviews_sha256'] == digest([]), 'instrument reviews')
            previous = digest(report)
        if scope == 'instrument':
            require(inst['qa_lineage'] == {'qa1':digest(qa[scope][0]), 'qa2':previous}, 'QA lineage')
        else:
            decisions(cross, qa[scope])


INVERSE = {'interprets':'interpreted_by','applies':'applied_by','reviews_validity_of':'validity_reviewed_by',
           'references':'referenced_by'}


def new_judgments(nodes, known, existing_judgments):
    """Use trusted projections, never caller assertions of uniqueness in a change."""
    if not nodes:
        return
    eclis, celexes = set(), set()
    for old in existing_judgments:
        require(type(old) is dict and type(old['ecli']) is str and type(old['celex']) is str
                and (old['ecli'] or old['celex']), 'judgment registry')
        if old['ecli']:
            eclis.add(old['ecli'].casefold())
        if old['celex']:
            celexes.add(old['celex'])
    # Additional collision check for version-one callers with a text-only
    # registry. Historical local IDs are not authoritative case identifiers.
    locals_seen = {ref.split('/', 1)[-1] for ref in known}
    if 'celex:32016R0679@oj:eng/case-BGH-VIZR10-24' in known:
        eclis.add('ECLI:DE:BGH:2024:181124UVIZR10.24.0'.casefold())
    for node in nodes:
        info = node['decision']
        require(node['id'] not in locals_seen and 'case-' + info['ecli'].replace(':', '-') not in locals_seen
                and info['ecli'].casefold() not in eclis and info.get('celex') not in celexes,
                'already registered: judgment')


def german_judgment(node, info, day):
    """Check supplied identifiers against one another, never mint a citation."""
    court, docket = info['court'], info['docket']
    require(court in ('BGH', 'BAG', 'BVerwG') and day.year >= 1949, 'German court')
    require(node['id'] == 'judgment-' + info['ecli'], 'judgment ECLI')
    prefix = f'ECLI:DE:{court}:{day.year}:{day:%d%m%y}'
    url = info['official_url']
    if court == 'BGH':
        match = re.fullmatch(r'([IVX]{1,6}) ZR ([1-9][0-9]{0,4})/([0-9]{2})', docket)
        require(match, 'BGH docket')
        senate, number, year = match.groups()
        route = re.fullmatch(
            r'https://www\.bundesgerichtshof\.de/SharedDocs/Entscheidungen/DE/Zivilsenate/'
            r'([IVX]+)_ZS/([0-9]{4})/([IVX]+)_ZR_+([1-9][0-9]*)-([0-9]{2})[A-Z]?\.pdf'
            r'\?__blob=publicationFile&v=[1-9][0-9]*', url)
        require(route and route.groups() == (senate, str(day.year), senate, number, year), 'official_url')
        stem = f'U{senate}ZR{number}.{year}'
    elif court == 'BAG':
        match = re.fullmatch(r'([1-9][0-9]?) AZR ([1-9][0-9]{0,4})/([0-9]{2})', docket)
        require(match, 'BAG docket')
        senate, number, year = match.groups()
        route = re.fullmatch(r'https://www\.bundesarbeitsgericht\.de/entscheidung/'
                             r'([0-9]+)-azr-([0-9]+)-([0-9]{2})/', url)
        require(route and route.groups() == match.groups(), 'official_url')
        stem = f'.U.{senate}AZR{number}.{year}'
    else:
        match = re.fullmatch(r'([1-9][0-9]?) C ([1-9][0-9]{0,4})\.([0-9]{2})', docket)
        require(match, 'BVerwG docket')
        senate, number, year = match.groups()
        route = re.fullmatch(r'https://www\.bverwg\.de/entscheidungen/pdf/'
                             r'([0-9]{6}U[0-9]+C[0-9]+\.[0-9]{2}\.[0-9])\.pdf', url)
        require(route and route[1] == info['ecli'].rsplit(':', 1)[-1], 'official_url')
        stem = f'U{senate}C{number}.{year}'
    require(re.fullmatch(re.escape(prefix + stem) + r'\.[0-9]', info['ecli']), 'German ECLI, date and docket')
    return docket


def judgment(node, seen, meta):
    info = node['decision']
    german = info['ecli'].startswith('ECLI:DE:')
    extended = german or 'docket' in info
    fields(info, 'ecli court official_url source_sha256 verified_on decision_date holding '
           'procedural_posture later_history notice' + ('' if german else ' celex') +
           (' docket decision_type source_language analysis_language' if extended else ''), 'decision')
    require(node['type'] == 'judicial_decision', 'judgment type')
    day = date(info['decision_date'])
    require(day <= date(info['verified_on']) <= date(meta['case_law_research']['cutoff_date']), 'decision dates')
    lang = 'de' if german else meta['akn4eu_frbr_language']
    if extended:
        require(info['decision_type'] == 'judgment' and info['source_language'] == lang and
                info['analysis_language'] == 'en', 'judgment type or language')
    court, ecli = info['court'], info['ecli']
    keys = {('ecli', ecli.casefold()), ('url', info['official_url']), ('source', info['source_sha256'])}
    if german:
        docket = german_judgment(node, info, day)
        require(info['holding'] != node['text'], 'holding must be an English explanation')
    else:
        celex = info['celex']
        require(court in ('C', 'T') and re.fullmatch('6[0-9]{4}'+court+'J[0-9]{4}', celex)
                and (1952 if court == 'C' else 1989) <= int(celex[1:5]) <= day.year
                and int(celex[-4:]) > 0 and node['id'] == 'judgment-'+celex, 'judgment CELEX')
        require(re.fullmatch('ECLI:EU:'+court+':'+str(day.year)+':[1-9][0-9]*', ecli), 'ECLI')
        require(info['official_url'] == f'https://eur-lex.europa.eu/legal-content/{lang.upper()}/TXT/?uri=CELEX:{celex}',
                'official_url')
        # The CELEX year is the filing year; the ECLI year is the decision year.
        docket = f'{court}-{int(celex[-4:])}/{celex[3:5]}'
        if extended:
            require(re.fullmatch(court + r'[-‑]' + docket[2:] + r'(?: P| PPU)?', info['docket']), 'judgment docket')
        keys.add(('celex', celex))
    keys.add(('judgment', court, day, docket))
    require(not seen.intersection(keys), 'duplicate judgment identity')
    check_sha(info['source_sha256'], 'judgment source_sha256')
    for k in ('holding','procedural_posture','later_history','notice'):
        prose(info[k], k)
    seen.update(keys)
