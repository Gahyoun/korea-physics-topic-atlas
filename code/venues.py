"""Allowlisted venue groups for the anonymous atlas."""
import re
import csv
from datetime import date


APS_ISSNS = {
    '0031-9007', '1079-7114',  # Physical Review Letters
    '1050-2947', '1094-1622', '2469-9926', '2469-9934',  # Physical Review A
    '1098-0121', '1550-235X', '2469-9950', '2469-9969',  # Physical Review B
    '0556-2813', '1089-490X', '2469-9985', '2469-9993',  # Physical Review C
    '0556-2821', '1089-4918', '2470-0010', '2470-0029',  # Physical Review D
    '1539-3755', '1550-2376', '2470-0045', '2470-0053',  # Physical Review E
    '0034-6861', '1539-0756',  # Reviews of Modern Physics
}
EPJ_ISSNS = {
    '1434-6001', '1434-601X', '1434-6028', '1434-6036', '1434-6044', '1434-6052',
    '1434-6060', '1434-6079', '1292-8941', '1292-895X', '2190-5444',
    '1951-6355', '1951-6401',  # The European Physical Journal Special Topics
}
APS_DOI = re.compile(
    r'^10\.1103/(?:physrev(?:[a-e]|lett|x|applied|fluids|materials|research|accelbeams|stper|stab|per|physeducres)?'
    r'|revmodphys)\.'
)
EPJ_TITLE = re.compile(r'^(?:the )?european physical journal\s*(?:[a-e]\b|plus\b|special topics\b)')


def venue_groups(source, doi, journal, legacy_flags):
    """Return only group bits, never journal strings or work identifiers."""
    issns = source.get('issn') or []
    if isinstance(issns, str):
        issns = [issns]
    serials = {str(value).upper() for value in [*issns, source.get('issn_l')]}
    title = (source.get('display_name') or journal).strip().lower()
    doi = re.sub(r'^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)', '', doi.strip().lower())
    aps = bool(legacy_flags & 1 or APS_ISSNS & serials or APS_DOI.match(doi))
    epj = bool(EPJ_ISSNS & serials or EPJ_TITLE.match(title))
    return int(aps) | (int(epj) << 1)


GROUP_LABELS = {
    'physics': '주요 물리 저널', 'aps': 'APS 주요 저널', 'epj': 'European Physical Journal 계열',
    'devices': '반도체·전자소자', 'materials': '재료·나노·광전자', 'acs': 'ACS 관련 저널',
}
# Stable slugs, canonical title, filter groups, print/electronic ISSNs, and exact DOI stems.
# The scope is an explicit journal list. Publisher prefixes alone do not establish a journal.
JOURNALS = (
    ('prl', 'Physical Review Letters', 'physics aps', '0031-9007 1079-7114', '10.1103/physrevlett.'),
    ('pra', 'Physical Review A', 'physics aps', '1050-2947 1094-1622 2469-9926 2469-9934', '10.1103/physreva.'),
    ('prb', 'Physical Review B', 'physics aps materials', '1098-0121 1550-235X 2469-9950 2469-9969', '10.1103/physrevb.'),
    ('prc', 'Physical Review C', 'physics aps', '0556-2813 1089-490X 2469-9985 2469-9993', '10.1103/physrevc.'),
    ('prd', 'Physical Review D', 'physics aps', '0556-2821 1089-4918 2470-0010 2470-0029', '10.1103/physrevd.'),
    ('pre', 'Physical Review E', 'physics aps', '1539-3755 1550-2376 2470-0045 2470-0053', '10.1103/physreve.'),
    ('prx', 'Physical Review X', 'physics aps', '2160-3308', '10.1103/physrevx.'),
    ('prx-quantum', 'PRX Quantum', 'physics aps', '2691-3399', '10.1103/prxquantum.'),
    ('pr-applied', 'Physical Review Applied', 'physics aps devices', '2331-7019', '10.1103/physrevapplied.'),
    ('pr-materials', 'Physical Review Materials', 'physics aps materials', '2475-9953', '10.1103/physrevmaterials.'),
    ('pr-research', 'Physical Review Research', 'physics aps', '2643-1564', '10.1103/physrevresearch.'),
    ('pr-fluids', 'Physical Review Fluids', 'physics aps', '2469-990X', '10.1103/physrevfluids.'),
    ('rmp', 'Reviews of Modern Physics', 'physics aps', '0034-6861 1539-0756', '10.1103/revmodphys.'),
    ('epja', 'The European Physical Journal A', 'physics epj', '1434-6001 1434-601X', ''),
    ('epjb', 'The European Physical Journal B', 'physics epj materials', '1434-6028 1434-6036', ''),
    ('epjc', 'The European Physical Journal C', 'physics epj', '1434-6044 1434-6052', '10.1140/epjc/'),
    ('epjd', 'The European Physical Journal D', 'physics epj', '1434-6060 1434-6079', ''),
    ('epje', 'The European Physical Journal E', 'physics epj', '1292-8941 1292-895X', ''),
    ('epj-plus', 'The European Physical Journal Plus', 'physics epj', '2190-5444', ''),
    ('epj-st', 'The European Physical Journal Special Topics', 'physics epj', '1951-6355 1951-6401', ''),
    ('physica-a', 'Physica A: Statistical Mechanics and its Applications', 'physics', '0378-4371 1873-2119', '10.1016/j.physa. 10.1016/s0378-4371 10.1016/0378-4371'),
    ('physica-b', 'Physica B: Condensed Matter', 'physics materials', '0921-4526', '10.1016/j.physb.'),
    ('nature-physics', 'Nature Physics', 'physics', '1745-2473 1745-2481', '10.1038/s41567-'),
    ('nature', 'Nature', 'physics', '0028-0836 1476-4687', '10.1038/s41586-'),
    ('science', 'Science', 'physics', '0036-8075 1095-9203', '10.1126/science.'),
    ('nature-communications', 'Nature Communications', 'physics materials', '2041-1723', '10.1038/s41467-'),
    ('science-advances', 'Science Advances', 'physics materials', '2375-2548', '10.1126/sciadv.'),
    ('nature-electronics', 'Nature Electronics', 'devices', '2520-1131', '10.1038/s41928-'),
    ('nature-nanotechnology', 'Nature Nanotechnology', 'devices materials', '1748-3387 1748-3395', '10.1038/s41565-'),
    ('nature-materials', 'Nature Materials', 'materials', '1476-1122 1476-4660', '10.1038/s41563-'),
    ('nature-photonics', 'Nature Photonics', 'physics devices materials', '1749-4885 1749-4893', '10.1038/s41566-'),
    ('apl', 'Applied Physics Letters', 'physics devices', '0003-6951 1077-3118', ''),
    ('apl-materials', 'APL Materials', 'materials', '2166-532X', ''),
    ('jap', 'Journal of Applied Physics', 'physics devices', '0021-8979 1089-7550', ''),
    ('aip-advances', 'AIP Advances', 'physics', '2158-3226', ''),
    ('jcp', 'The Journal of Chemical Physics', 'physics materials', '0021-9606 1089-7690', ''),
    ('pop', 'Physics of Plasmas', 'physics', '1070-664X 1089-7674', ''),
    ('jpcm', 'Journal of Physics: Condensed Matter', 'physics materials', '0953-8984 1361-648X', ''),
    ('jphysd', 'Journal of Physics D: Applied Physics', 'physics devices', '0022-3727 1361-6463', ''),
    ('njp', 'New Journal of Physics', 'physics', '1367-2630', ''),
    ('ropp', 'Reports on Progress in Physics', 'physics', '0034-4885 1361-6633', ''),
    ('nanotechnology', 'Nanotechnology', 'devices materials', '0957-4484 1361-6528', ''),
    ('sst', 'Semiconductor Science and Technology', 'devices', '0268-1242 1361-6641', ''),
    ('jjap', 'Japanese Journal of Applied Physics', 'physics devices', '0021-4922 1347-4065', ''),
    ('apex', 'Applied Physics Express', 'physics devices', '1882-0778 1882-0786', ''),
    ('ted', 'IEEE Transactions on Electron Devices', 'devices', '0018-9383 1557-9646', '10.1109/ted.'),
    ('edl', 'IEEE Electron Device Letters', 'devices', '0741-3106 1558-0563', '10.1109/led.'),
    ('jeds', 'IEEE Journal of the Electron Devices Society', 'devices', '2168-6734', '10.1109/jeds.'),
    ('jssc', 'IEEE Journal of Solid-State Circuits', 'devices', '0018-9200 1558-173X', '10.1109/jssc.'),
    ('sst-electronics', 'Solid-State Electronics', 'devices', '0038-1101', '10.1016/j.sse.'),
    ('mse', 'Materials Science in Semiconductor Processing', 'devices materials', '1369-8001', '10.1016/j.mssp.'),
    ('superlattices', 'Superlattices and Microstructures', 'devices materials', '0749-6036', '10.1016/j.spmi.'),
    ('micro-nano', 'Micro and Nanostructures', 'devices materials', '2773-0123', '10.1016/j.micrna.'),
    ('thin-solid-films', 'Thin Solid Films', 'devices materials', '0040-6090', '10.1016/j.tsf.'),
    ('pr-elsevier', 'Physics Reports', 'physics', '0370-1573', '10.1016/j.physrep.'),
    ('plb', 'Physics Letters B', 'physics', '0370-2693', '10.1016/j.physletb.'),
    ('nima', 'Nuclear Instruments and Methods in Physics Research Section A', 'physics', '0168-9002', '10.1016/j.nima.'),
    ('jhep', 'Journal of High Energy Physics', 'physics', '1029-8479', '10.1007/jhep'),
    ('optica', 'Optica', 'physics materials', '2334-2536', '10.1364/optica.'),
    ('optics-express', 'Optics Express', 'physics materials', '1094-4087', '10.1364/oe.'),
    ('optics-letters', 'Optics Letters', 'physics materials', '0146-9592 1539-4794', '10.1364/ol.'),
    ('advanced-materials', 'Advanced Materials', 'devices materials', '0935-9648 1521-4095', '10.1002/adma.'),
    ('afm', 'Advanced Functional Materials', 'devices materials', '1616-301X 1616-3028', '10.1002/adfm.'),
    ('aem', 'Advanced Electronic Materials', 'devices materials', '2199-160X', '10.1002/aelm.'),
    ('small', 'Small', 'devices materials', '1613-6810 1613-6829', '10.1002/smll.'),
    ('jacs', 'Journal of the American Chemical Society', 'acs materials', '0002-7863 1520-5126', '10.1021/jacs. 10.1021/ja'),
    ('acs-nano', 'ACS Nano', 'acs devices materials', '1936-0851 1936-086X', '10.1021/acsnano. 10.1021/nn'),
    ('nano-letters', 'Nano Letters', 'acs devices materials', '1530-6984 1530-6992', '10.1021/acs.nanolett. 10.1021/nl'),
    ('acs-ami', 'ACS Applied Materials & Interfaces', 'acs devices materials', '1944-8244 1944-8252', '10.1021/acsami. 10.1021/am'),
    ('acs-aem', 'ACS Applied Electronic Materials', 'acs devices materials', '2637-6113', '10.1021/acsaelm.'),
    ('acs-anm', 'ACS Applied Nano Materials', 'acs devices materials', '2574-0970', '10.1021/acsanm.'),
    ('acs-photonics', 'ACS Photonics', 'acs devices materials', '2330-4022', '10.1021/acsphotonics.'),
    ('acs-materials-lett', 'ACS Materials Letters', 'acs materials', '2639-4979', '10.1021/acsmaterialslett.'),
    ('chem-mater', 'Chemistry of Materials', 'acs materials', '0897-4756 1520-5002', '10.1021/acs.chemmater. 10.1021/cm'),
    ('jpc-lett', 'The Journal of Physical Chemistry Letters', 'acs physics materials', '1948-7185', '10.1021/acs.jpclett. 10.1021/jz'),
    ('jpc-c', 'The Journal of Physical Chemistry C', 'acs materials', '1932-7447 1932-7455', '10.1021/acs.jpcc.'),
    ('acs-energy-lett', 'ACS Energy Letters', 'acs materials', '2380-8195', '10.1021/acsenergylett.'),
    ('acs-apm', 'ACS Applied Polymer Materials', 'acs materials', '2637-6105', '10.1021/acsapm.'),
    ('acs-applied-energy', 'ACS Applied Energy Materials', 'acs materials', '2574-0962', '10.1021/acsaem.'),
    ('acs-omega', 'ACS Omega', 'acs', '2470-1343', '10.1021/acsomega.'),
)


def title_key(title):
    return re.sub(r'[^a-z0-9]', '', re.sub(r'^the\s+', '', title.lower().strip()))


JOURNAL_BY_ISSN = {issn: key for key, _, _, issns, _ in JOURNALS for issn in issns.split()}
JOURNAL_BY_TITLE = {title_key(title): key for key, title, _, _, _ in JOURNALS}
# Legacy ACS DOI codes are valid only when immediately followed by an article number.
DOI_STEMS = [(re.compile(re.escape(stem) + (r'\d' if re.fullmatch(r'10\.1021/[a-z]{2}', stem) else '')), key)
             for key, _, _, _, stems in JOURNALS for stem in stems.split()]


def journal_catalog():
    return [dict(id=key, title=title, groups=groups.split(),
                 publisher=publisher(groups.split(), issns.split(), stems.split()))
            for key, title, groups, issns, stems in JOURNALS]


PUBLISHERS = {
    'aps': 'American Physical Society (APS)', 'epj': 'EPJ 공동 발행',
    'springer-nature': 'Springer Nature', 'aaas': 'AAAS', 'aip': 'AIP Publishing',
    'iop': 'IOP Publishing', 'ieee': 'IEEE', 'elsevier': 'Elsevier',
    'optica': 'Optica Publishing Group', 'wiley': 'Wiley', 'acs': 'American Chemical Society (ACS)',
}
PUBLISHER_PREFIXES = {
    '10.1038/': 'springer-nature', '10.1007/': 'springer-nature',
    '10.1126/': 'aaas', '10.1109/': 'ieee', '10.1016/': 'elsevier',
    '10.1364/': 'optica', '10.1002/': 'wiley',
}
PUBLISHER_ISSNS = {
    '0003-6951': 'aip', '2166-532X': 'aip', '0021-8979': 'aip', '2158-3226': 'aip',
    '0021-9606': 'aip', '1070-664X': 'aip',
    '0953-8984': 'iop', '0022-3727': 'iop', '1367-2630': 'iop', '0034-4885': 'iop',
    '0957-4484': 'iop', '0268-1242': 'iop', '0021-4922': 'iop', '1882-0778': 'iop',
}


def publisher(groups, issns, stems):
    for key in ('aps', 'epj', 'acs'):
        if key in groups:
            return key
    for issn in issns:
        if issn in PUBLISHER_ISSNS:
            return PUBLISHER_ISSNS[issn]
    for stem in stems:
        for prefix, key in PUBLISHER_PREFIXES.items():
            if stem.startswith(prefix):
                return key
    raise ValueError(f'No publisher defined for {issns}')


def scie_snapshot(path, as_of):
    """Match an authorized SCIE-only ISSN list to public journal IDs."""
    stamp = date.fromisoformat(as_of).isoformat()
    with path.open(encoding='utf-8-sig', newline='') as stream:
        reader = csv.DictReader(stream)
        if not reader.fieldnames or 'issn' not in reader.fieldnames:
            raise ValueError('SCIE CSV requires an issn column')
        serials = {row['issn'].strip().upper() for row in reader if row.get('issn', '').strip()}
    if not serials or any(not re.fullmatch(r'[0-9]{4}-[0-9]{3}[0-9X]', value) for value in serials):
        raise ValueError('SCIE CSV requires hyphenated ISSNs')
    ids = sorted({JOURNAL_BY_ISSN[value] for value in serials if value in JOURNAL_BY_ISSN})
    if not ids:
        raise ValueError('SCIE CSV has no matches in the atlas journal catalog')
    return dict(as_of=stamp,journals=ids)


def journal_code(source, doi, journal, legacy_flags):
    """Return the allowlisted journal key, 0 for other journals, or None for missing venue metadata."""
    issns = source.get('issn') or []
    if isinstance(issns, str):
        issns = [issns]
    serials = [value.strip().upper() for value in [source.get('issn_l'), *issns] if value]
    ids = {JOURNAL_BY_ISSN[issn] for issn in serials if issn in JOURNAL_BY_ISSN}
    if len(ids) == 1:
        return ids.pop()
    if len(ids) > 1:
        return None
    source_title = source.get('display_name') if source.get('type') in (None, 'journal') else None
    for title in (source_title, journal):
        key = JOURNAL_BY_TITLE.get(title_key(title or ''))
        if key:
            return key
    doi = re.sub(r'^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)', '', doi.strip().lower())
    for match, key in DOI_STEMS:
        if match.match(doi):
            return key
    if legacy_flags & 1:
        return 'pre'
    if legacy_flags & 2:
        return 'physica-a'
    return 0 if source.get('type') == 'journal' and (serials or source_title) or journal else None
