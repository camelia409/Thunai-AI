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
bayam bayama bayamaa payama payam kavalai kavala kavalaiya kobam santhosham santhoshama sogam sogama thanimai
varutham varuthama sorvu sorvaa mudinjiduchu edukala edukkala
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


# A06: Tanglish is often written (and transcribed by speech-to-text) entirely in Tamil script, with English
# words spelled in Tamil letters ("எனக்கு நைட்டு ஸ்லீப் வரல"). Native Tamil words never start with a
# consonant cluster (ஸ்லீப், ப்ராப்ளம், ட்ரீட்மென்ட்) and rarely use ஃப (f), so those mark English
# loanwords; a small lexicon covers common loanwords without either marker.
_TAMIL_WORD = re.compile(r"[\u0B80-\u0BFF]+")
_CLUSTER_START = re.compile(r"^[\u0B95-\u0BB9]\u0BCD")      # consonant + pulli at word start
LOANWORDS_TAMIL_SCRIPT = ("நைட்", "ஸ்லீப்", "மிஸ்", "ஹஸ்பண்ட்", "டாக்டர்", "ஹாஸ்பிட்டல்", "ஸ்கேன்", "டென்ஷன்",
                          "ஃபீல்", "டயர்ட்", "ஹேப்பி", "சாரி", "தேங்க்ஸ்", "ஓகே", "டைம்", "ஆபீஸ்", "கீமோ", "வொய்ஃப்",
                          "ஹேட்", "செல்ஃப்", "மம்மி", "டாடி", "லவ்", "ரிப்போர்ட்", "டெஸ்ட்", "மெடிசின்", "டேப்லெட்",
                          "பிரண்ட்", "ஃப்ரெண்ட்", "சூசைட்", "வாண்ட்", "டோண்ட்", "பேஷண்ட்", "நர்ஸ்", "ஸ்கூல்", "போன்",
                          "டிவி", "மேட்ச்", "டிரீட்மென்ட்", "பெயின்", "வொர்க்", "லைஃப்")


def tamil_script_loanwords(text: str) -> int:
    count = 0
    for w in _TAMIL_WORD.findall(text):
        if _CLUSTER_START.match(w) or "ஃப" in w or w.startswith(LOANWORDS_TAMIL_SCRIPT):
            count += 1
    return count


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
        if re.search(r"[A-Za-z]{3,}", text) or tamil_script_loanwords(text):
            return ResolvedLanguage.mixed
        return ResolvedLanguage.ta
    lex, suf, eng = tanglish_score(text)
    # Clear evidence: two romanized Tamil words, or one plus a Tamil verb ending,
    # and Tamil evidence not outweighed by English function words.
    if lex >= 2 or (lex >= 1 and suf >= 1):
        return ResolvedLanguage.mixed if lex + suf >= eng / 2 else ResolvedLanguage.en
    if lex == 1 and len(_WORD.findall(text.lower())) <= 3 and eng == 0:
        return ResolvedLanguage.mixed  # very short utterance such as "romba kashtam"
    return ResolvedLanguage.en
