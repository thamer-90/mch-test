"""Local display spelling for names without a staff-supplied English spelling."""
import re
import unicodedata

COMMON = {
    "محمد":"Mohammed", "احمد":"Ahmed", "علي":"Ali", "عمر":"Omar", "عائشة":"Aisha",
    "عبدالله":"Abdullah", "عبدالرحمن":"Abdulrahman", "عبدالعزيز":"Abdulaziz",
    "عبد":"Abdul", "الله":"Allah", "خالد":"Khalid", "خلف":"Khalaf", "فيصل":"Faisal",
    "سعود":"Saud", "فهد":"Fahad", "سارة":"Sarah", "ساره":"Sarah", "نورة":"Noura",
    "نوره":"Noura", "مشاعل":"Mashael", "هند":"Hind", "هلاله":"Helalah", "هلالة":"Helalah",
    "مشعان":"Mishaan", "تركي":"Turki", "ثامر":"Thamer", "الشمري":"Alshammari",
    "الفريدي":"Alfraidy", "المطير":"Almutair", "الهمزاني":"Alhamzani",
}
LETTERS = str.maketrans(dict(zip("ابتثجحخدذرزسشصضطظعغفقكلمنهويىةؤئء",
    "a b t th j h kh d dh r z s sh s d t z a gh f q k l m n h w y a ah u i '".split())))

def english_spelling(name):
    def convert(match):
        word = unicodedata.normalize("NFKD",match.group())
        word = "".join(c for c in word if not unicodedata.combining(c) and c!="ـ")
        if word in COMMON:
            return COMMON[word]
        prefix = "Al" if word.startswith("ال") else ""
        stem = word[2:] if prefix else word
        return prefix+stem.translate(LETTERS).capitalize()
    return re.sub(r"[ء-يٰ]+",convert,name)

def display_names(row):
    original=row["display_name"]
    return [original,row["english_name"] or english_spelling(original) or original]
