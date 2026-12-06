import re,html,unicodedata
def clean(s):
 return re.sub(r'[\s‐‑‒–—−-]+',' ',unicodedata.normalize('NFKC', re.sub('<[^<>]{1,100}>','', html.unescape(s or '')))).lower()
# Explicit concepts, not units of length or generic mentions of data.
patterns={
'nano':r'\bnano ?(?:physic|scien|tech|material|scale|structur|crystal|tub|particle|wire|rod|ribbon|flake|layer|sheet|cluster|composit|fabricat|photon|optic|magnet|por|plasmon|mechanic|antenna|cavit|devic|dot|fiber|disc|disk|sensor)\w*|\bquantum dots?\b|나노(?!\s*미터|\s*초)|양자점',
'semi':r'\b(?:semi ?conduct(?:or\w*|ing)|transistors?|mosfets?|cmos|photovoltaics?|solar cells?|oleds?|light emitting diodes?|photodiodes?|photodetectors?|p n junctions?|thin film transistors?|nonvolatile memory)\b|반도체|트랜지스터|태양\s*전지|발광\s*다이오드|광\s*검출기',
'data':r'\b(?:data science|big data|data mining|data driven|machine learning|deep learning|reinforcement learning|artificial intelligence|neural networks?|pattern recognition|random forests?|support vector machines?)\b|빅\s*데이터|기계\s*학습|딥\s*러닝|인공\s*지능|신경망|데이터\s*(?:과학|마이닝|기반)',
'info':r'\b(?:information (?:theory|processing|entropy)|mutual information|quantum (?:information|computing|computation|cryptography|communication)|complex networks?|network science|time series analysis)\b|정보\s*이론|양자\s*(?:정보|컴퓨|계산|통신|암호)|복잡\s*네트워크|시계열\s*분석',
'semi_mat':r'\b(?:gallium (?:nitride|arsenide)|silicon carbide|molybdenum disulfide|zinc oxide|(?:amorphous|polycrystalline) silicon|gaas|gan|inas|ingan|algan|algaas|ingaas|cdse|cdte|mos ?2|ws ?2|wse ?2|mose ?2|zno)\b|질화갈륨|탄화규소|산화아연',
'nano_mat':r'\b(?:graphene|two dimensional materials?|2d materials?|monolayers?|quantum wells?)\b|그래핀|단층|양자우물'}
rx={k:re.compile(v) for k,v in patterns.items()}
def flags(text):
 s=clean(text)
 return {k:bool(r.search(s)) for k,r in rx.items()}
