"""Language detection for typed/transcribed text (owner: Abi). A05.

Explicit selection always wins. In auto mode:
- Tamil script only            -> ta
- Tamil script + Latin words   -> mixed
- Latin only: romanized Tamil (Tanglish) is recognised from a lexicon of common
  romanized Tamil words and spellings plus a few distinctive Tamil verb endings.
  A single lexicon word in a longer English sentence (e.g. a name) is not enough;
  English stays English unless the Tamil evidence is clear.
PROTOTYPE heuristics: needs native-speaker review and a larger test set.
"""
from __future__ import annotations

import re

from app.core.contracts.schemas import Language, ResolvedLanguage

_TAMIL = re.compile(r"[஀-௿]")
_WORD = re.compile(r"[a-z]+")

# Common romanized Tamil words, including frequent spelling variants. Only words that
# are not also ordinary English words (no "en", "a", "la", "pa", "po", "ana" ...).
TANGLISH_WORDS = frozenset("""
enakku ennaku enaku enakkey ennake enake ennaike naan naa nee ni neenga neengal ungal unga ungalukku
avan aval avanga avar ivan ival ivanga naanga naama namma nammaloda ennoda ennudaya unnoda
enna ennada ennadi yenna yen yaaru yaar enga engey eppo eppadi epdi evlo evalavu ethukku edhukku
irukku iruku irku irukken irukkan irukkanga irundha irundhuchu irunthathu iruntha irukum irukkum
illa illai ille illama illaama illamal venum venam venaam vendam vendaam vendum
romba rombha konjam konja nalla nallaa nallathu nalladhu kashtam kashtama kastam kastama kashtamaa
bayam bayama bayamaa bayamaa payama payam kavalai kavala kobam santhosham sogam sogama thanimai
theriyala therila theriyalai theriyum therinjirukku puriyala puriyudhu puriyuthu
aluga azhuga alugai azhugai alugaya azhugaiya aludhen azhudhen alren azhuren
varuthu varudhu varala varalai varuven varen vandhuchu vanthuchu vandhu vanthu varuma
poganum poganum ponum poren poitu poyitu ponen pogala pogudhu poyiduchu
pannanum pannunga pannu panren pannren panniten pannalaama pannalama panradhu panrathu pannala
sollu sollunga solren solla sonnaanga sonnanga sonnen solre solrathu
mudiyala mudiyalai mudiyadhu mudiyathu mudiyum thaanga thanga
naalaikku naalaiku nalaiku naalaki inniki innaikku innaiku inaiku nethu neththu ippo ippove appo
amma appa akka anna thambi thangachi thangai paati thatha patti thaatha magan magal maganum
purushan pondatti pondaatti veetukaarar manaivi kanavar
saapadu saappadu saapten saaptiya thookam thookkam thoongala thoonga
kitta kooda pathi pathhi mattum dhaan thaan dhan thane vittu vitu kalti kaalti
aagudhu aaguthu aachu aayiduchu aagala aagum pannitu sethu sethuralaam saaganum
maathirai marundhu marunthu oosi vali valikkuthu valikudhu kaichal
""".split())

# Distinctive romanized Tamil verb/case endings, used only as supporting evidence.
# ("-ala" and "-ren" are deliberately excluded: Kerala, children, Warren.)
_SUFFIX = re.compile(r"(?:kku|kkum|ttu|chu|nga|ngal|anum|uthu|udhu|iruku|irukku|ppa|ppen|aama|alaama)$")
_ENGLISH_COMMON = frozenset("""
i me my you your we our he she they it is am are was were be been the a an and or but to of in on at for
with from this that these those not no yes do did does have has had will would can could should what
how why when where who which so very much too just really feel feeling want need today tomorrow night
""".split())


def tanglish_score(text: str) -> tuple[int, int, int]:
    """(lexicon hits, suffix-only hits, english function-word hits) for Latin text."""
    words = _WORD.findall(text.lower())
    lex = sum(1 for w in words if w in TANGLISH_WORDS)
    suf = sum(1 for w in words if w not in TANGLISH_WORDS and w not in _ENGLISH_COMMON
              and len(w) >= 5 and _SUFFIX.search(w))
    eng = sum(1 for w in words if w in _ENGLISH_COMMON)
    return lex, suf, eng


def detect_language(text: str, hint: str | None) -> ResolvedLanguage:
    if hint and hint != Language.auto.value:
        return ResolvedLanguage(hint)
    if _TAMIL.search(text):
        return ResolvedLanguage.mixed if re.search(r"[A-Za-z]{3,}", text) else ResolvedLanguage.ta
    lex, suf, eng = tanglish_score(text)
    # Clear evidence: two romanized Tamil words, or one plus a Tamil verb ending,
    # and Tamil evidence not outweighed by English function words.
    if lex >= 2 or (lex >= 1 and suf >= 1):
        return ResolvedLanguage.mixed if lex + suf >= eng / 2 else ResolvedLanguage.en
    if lex == 1 and len(_WORD.findall(text.lower())) <= 3 and eng == 0:
        return ResolvedLanguage.mixed  # very short utterance such as "romba kashtam"
    return ResolvedLanguage.en
