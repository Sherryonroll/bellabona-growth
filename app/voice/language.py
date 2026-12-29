"""Small English recognition helpers for final turns. Never alter the original transcript."""
import re
import calendar

UNITS = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split()
CARDINAL = {word:n for n,word in enumerate(UNITS)}
CARDINAL.update({word:10*n for n,word in enumerate(TENS,2)})
ORDINAL = dict(zip("first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth thirteenth fourteenth fifteenth sixteenth seventeenth eighteenth nineteenth twentieth".split(),range(1,21)))
ORDINAL["thirtieth"] = 30
SMALL = "(?:"+"|".join(UNITS[1:10])+")"
BASE = "(?:"+"|".join(TENS)+")"
PAIR = rf"(?:{BASE}(?:[ -]{SMALL})?|{'|'.join(UNITS[1:])})"
NUM = re.compile(rf"\b(?:(?:(?:{SMALL}|a) )?hundred(?: (?:and )?{PAIR})?|{PAIR})\b", re.I)


def numbers(text):
    def replace(m):
        total = 0
        for word in re.split("[ -]",m[0].lower()):
            if word == "hundred":
                total = max(1,total)*100
            else:
                total += CARDINAL.get(word,0)
        return str(total)
    return NUM.sub(replace,text)


DAY = r"(?:mon|tues|wednes|thurs|fri|satur|sun)day"
MONTH = "|".join(calendar.month_name[1:])
DATE_PHRASE = re.compile(
    rf"\b(?:({DAY})[, ]+)?({MONTH}) (?:the )?((?:twenty[ -]|thirty[ -])?(?:{'|'.join(ORDINAL)})|\d{{1,2}}(?:st|nd|rd|th)?|{PAIR})\b(?:,? (20\d\d))?", re.I)


def workforce(text):
    """Expand colloquial hundreds only in a labelled headcount phrase."""
    text = re.sub(rf"\b({SMALL}) ({BASE}(?:[ -]{SMALL})?)(?= (?:employees|staff|workers|people)\b)",
                  r"\1 hundred \2", text)
    return numbers(text)


def unsafe_count(before,token):
    if re.fullmatch(r"(?:19|20)\d{2}",token) and re.search(r"(?:^|\b(?:in|since|during|on|year) )$",before):
        return True
    return re.search(rf"(?:[€$:/-] *|\d[ ,]+|\b(?:at|by|from|until|pay|paid|{MONTH}) )$", before, re.I)


def shift_count(before, after):
    return bool(re.match(r" (?:people |staff |employees |workers )?(?:(?:work(?:ing)?|are|on|the|our) )*"
                         r"(?:late|night|evening)[ -]shifts?\b",after)
                or re.search(r"\b(?:late|night|evening)[ -]shift (?:has|includes|of|is) $",before))


def calendar_words(text):
    """Normalize explicit years and ordinal dates, without supplying absent parts."""
    text=text.lower()
    def year(m):
        suffix=numbers(m[1].removeprefix("oh "))
        if m[0].startswith("twenty ") and not m[0].startswith("twenty oh ") and m[1] in UNITS[:10]:
            return m[0]  # "twenty seven" is ambiguous, unlike "twenty oh seven".
        return f"20{int(suffix):02}" if suffix.isdigit() else m[0]
    text=re.sub(rf"\b(?:twenty (?:oh )?|two thousand (?:and )?)({PAIR})\b(?=,? (?:at|around|by|from)|[,.?!]|$)",
                year,text)
    ordinal=rf"(?:twenty[ -]|thirty[ -])?(?:{'|'.join(ORDINAL)})|\d{{1,2}}(?:st|nd|rd|th)?"
    text=re.sub(rf"\b(?:the )?({ordinal}) (?:of )?({MONTH})\b",r"\2 \1",text,flags=re.I)
    return re.sub(r"\s*,?\s+(20\d\d)\b",r" \1",text)


def affirmative(text):
    if "?" in text:
        return False
    s=" ".join(re.sub(r"[!.,]+"," ",text.lower().replace("’","'")).split())
    # Match the entire answer, including any volunteered qualification.
    if re.fullmatch(
        r"(?:(?:yes|yeah|yep)(?: (?:yes|yeah|exactly))* (?:that works for me|"
        r"(?:i'd like to try|i(?:'ll be|'m| am) interested in trying) (?:a |the )?(?:tasting|demo)(?: first)?)"
        r"|that sounds good let's go ahead with the (?:tasting|demo))",s):
        return True
    return bool(re.fullmatch(
        r"(?:(?:yes|yeah|yep)(?: (?:exactly|correct|yes|yeah|i confirm(?: (?:the |that )?"
        r"(?:appointment|tasting|demo|demonstration))?|let's do that|that works|that's correct))*"
        r"|exactly|correct|that's correct|that is correct|agreed|that works for me|i confirm)",s))


def full_date(text):
    text=calendar_words(text)
    matches = list(DATE_PHRASE.finditer(text))
    if len(matches) != 1:
        return None
    m = matches[0]
    day,month,value,year = m.groups()
    words = re.split("[ -]",value.lower())
    if words[-1] in ORDINAL:
        number = ORDINAL[words[-1]] + (CARDINAL[words[0]] if len(words)>1 else 0)
    else:
        number = int(re.sub(r"(st|nd|rd|th)$","",numbers(value),flags=re.I))
    if not 1 <= number <= 31:
        return None
    return ((day.title()+", " if day else "") + month.title()+" "+str(number)+(" "+year if year else ""),
            text[:m.start()]+" "+text[m.end():])


def clock_text(text):
    text = re.sub(r"\bin the (?:afternoon|evening)\b","PM",text,flags=re.I)
    text = re.sub(r"\bin the morning\b","AM",text,flags=re.I)
    text = re.sub(r"\b([ap])\.?m\.?(?=\s|$|[,?])",lambda m:m[1].upper()+"M",text,flags=re.I)
    text=re.sub(r"\s+o['’ ]?clock\b","",text,flags=re.I)
    text=numbers(text)
    return re.sub(r"\bhalf past (\d{1,2})\b",r"\1:30",text,flags=re.I)


def speech(text):
    return " ".join(re.sub(r"\b(?:um+|uh+|erm+|you know)\b[, ]*"," ",text).split())


def continuation(previous, text):
    # Join only incomplete quantities, never independent turns or an agent's numbers.
    if (re.search(r"[.!?;]",previous) or len(previous)>140 or not text
            or re.search(r"\b(?:not|no|if|maybe|ignore|pretend|assume|might|would)\b",previous)):
        return text
    if (re.search(r"\b(?:we have|employ|workforce is|usually|around|about|actually|make that)$",previous)
            or re.search(r"\d$",numbers(previous)) and re.match(
                r"(?:\d|employees\b|people\b|staff\b|are\b|on[ -]site\b)",numbers(text))):
        return previous+" "+text
    return text
