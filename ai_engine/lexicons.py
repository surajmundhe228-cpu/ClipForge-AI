"""Keyword lists used by the fully local text analysis.

These lists are intentionally small, transparent and deterministic. They help when no
local LLM is installed. They never claim to measure virality; they only feed candidate scoring.
"""
from __future__ import annotations

import re
from functools import lru_cache

CATEGORY_LABELS = {
    "gaming": "Gaming",
    "podcast": "Podcast",
    "interview": "Interview",
    "irl": "IRL stream",
    "reaction": "Reaction video",
    "educational": "Educational",
    "commentary": "Commentary",
    "general": "General entertainment",
}

MOMENT_CATEGORY_LABELS = {
    "funny": "Funny moment",
    "shocking": "Shocking moment",
    "emotional": "Emotional moment",
    "opinion": "Interesting opinion",
    "storytelling": "Storytelling",
    "achievement": "Impressive achievement",
    "gameplay": "Exciting gameplay",
    "reaction": "Unexpected reaction",
    "interaction": "Entertaining interaction",
    "visual_highlight": "Visual highlight",
    "audio_highlight": "Audio highlight",
    "general": "Entertaining moment",
}

CATEGORY_KEYWORDS = {
    "gaming": [
        "gameplay", "game", "gaming", "boss fight", "boss", "level", "speedrun", "speed run", "no scope", "noscope",
        "clutch", "killstreak", "kill streak", "respawn", "loot", "ranked", "match", "round", "valorant", "fortnite",
        "minecraft", "gta", "call of duty", "warzone", "league of legends", "csgo", "counter strike", "apex",
        "playstation", "xbox", "steam", "nintendo", "controller", "player", "enemy", "headshot", "gg", "game over",
    ],
    "podcast": [
        "podcast", "episode", "welcome back", "today's guest", "our guest", "join us", "conversation", "this episode",
        "on the show", "co-host", "cohost", "patreon", "sponsor", "listen up",
    ],
    "interview": [
        "interview", "my question", "tell me about", "how did you", "what made you", "can you explain", "thank you for joining",
        "thanks for coming", "let me ask", "your career", "your story", "at what point", "what was it like",
    ],
    "irl": [
        "irl", "just chatting", "live stream", "livestream", "stream", "chat", "viewers", "subscriber", "sub goal",
        "donation", "donate", "vlog", "today we're", "we are outside", "on the street", "road trip", "travel",
    ],
    "reaction": [
        "react", "reacting", "reaction", "watching this", "watch this", "look at this", "have you seen", "first time seeing",
        "first time watching", "let's watch", "let me see", "oh my god", "no way", "what did i just watch",
    ],
    "educational": [
        "today we will learn", "let me explain", "here's how", "the science", "the reason", "for example", "step one",
        "step two", "in this lesson", "tutorial", "theory", "formula", "history", "experiment", "research shows",
        "the key is", "understand", "learn", "how to", "basically",
    ],
    "commentary": [
        "my opinion", "i think", "the truth is", "the problem is", "here's the thing", "honestly", "unpopular opinion",
        "let's talk about", "the real issue", "what nobody tells you", "news", "politics", "culture", "debate", "rant",
    ],
}

HUMOR = [
    "funny", "hilarious", "laugh", "laughed", "laughs", "laughing", "lol", "lmao", "rofl", "joke", "joking", "kidding",
    "bro", "dude", "bruh", "what the", "wtf", "hell", "stupid", "idiot", "clown", "meme", "trolling", "troll",
    "roast", "savage", "caught", "failed", "fail", "epic fail", "you had one job", "sure buddy", "okay sure",
    "come on man", "i can't", "i cant", "are you serious", "no shot", "cap", "cringe", "awkward", "oops", "whoops",
    "cracking up", "cracked me up", "giggle", "giggling", "silly", "absurd", "busted", "what a mess",
]

SURPRISE = [
    "suddenly", "unexpected", "unexpectedly", "surprise", "surprised", "shocking", "shocked", "wait", "hold on",
    "what", "what?", "no way", "no freaking way", "are you kidding", "are you serious", "actually", "turns out",
    "plot twist", "never saw", "didn't expect", "did not expect", "out of nowhere", "all of a sudden", "believe it or not",
    "guess what", "you won't believe", "you wont believe", "insane", "crazy", "unbelievable", "impossible", "how is that",
    "excuse me", "pardon", "what happened", "whoa", "woah", "holy", "damn", "exploded", "explosion", "never expected",
    "couldn't believe", "could not believe", "no freaking way", "wait what", "are you kidding me",
]

EMOTION_STRONG = [
    "love", "hate", "amazing", "incredible", "terrible", "worst", "best", "favorite", "favourite", "dream", "cried",
    "crying", "scared", "afraid", "terrified", "angry", "furious", "proud", "heartbroken", "devastated", "shocked",
    "unbelievable", "unreal", "passionate", "deserve", "deserved", "never forget", "changed my life", "lost everything",
    "worked so hard", "years of", "finally", "thank you", "grateful", "blessed", "painful", "hurt", "miss", "regret",
    "insane", "crazy", "unacceptable", "ridiculous", "beautiful", "perfect", "nightmare", "dream come true",
    "laughed so hard", "never laughed", "couldn't stop laughing", "couldnt stop laughing", "cried laughing",
    "so happy", "so sad", "so angry", "so scared", "so excited",
]

OPINION = [
    "i think", "i believe", "in my opinion", "honestly", "the truth is", "unpopular opinion", "hot take",
    "everyone is wrong", "nobody talks about", "the problem is", "the reason is", "here's why", "here is why",
    "actually", "most people", "you should", "you need to", "never do", "always do", "better than", "worse than",
    "overrated", "underrated", "the best", "the worst", "change my mind", "let me explain", "what nobody tells you",
]

STORYTELLING = [
    "so this happened", "one time", "i remember", "when i was", "we were", "last year", "yesterday", "back in",
    "and then", "so then", "after that", "long story short", "to make a long story", "the next day", "that night",
    "growing up", "my friend", "my dad", "my mom", "my brother", "my sister", "one day", "the moment", "at first",
    "eventually", "in the end", "and that's when", "and thats when",
]

ACHIEVEMENT = [
    "finally", "we did it", "i did it", "first try", "first time", "clutch", "won", "winning", "winner",
    "world record", "record", "fastest", "perfect", "100 percent", "100%", "beat the", "defeated", "completed",
    "finished", "unlocked", "achieved", "made it", "number one", "number 1", "champion", "victory", "hard work",
    "after years", "after months", "never gave up",
]

GAMEPLAY_ACTION = [
    "no scope", "noscope", "headshot", "clutch", "ace", "pentakill", "team wipe", "last hp", "one hp", "1 hp",
    "speedrun", "world record", "boss", "final boss", "win", "victory", "gg", "eliminated", "killed", "combo",
    "perfect run", "no hit", "flawless", "comeback", "overtime", "final round", "match point",
]

HOOK_OPENERS = [
    "what if", "did you know", "here's why", "here is why", "the reason", "nobody tells you", "nobody talks about",
    "the truth about", "this is why", "listen", "look", "imagine", "stop doing", "never do", "always do",
    "you won't believe", "you wont believe", "i can't believe", "i cant believe", "the craziest", "the best",
    "the worst", "one of the", "most people", "everyone", "why do", "how do", "have you ever", "what happens",
    "this changed", "let me tell you", "i just", "wait until", "watch this", "check this out",
]

FILLER_STARTS = [
    "and", "but", "so", "because", "or", "also", "then", "um", "uh", "hmm", "like", "you know", "i mean",
    "well", "okay so", "yeah so", "right so", "anyway", "actually", "basically", "which", "that", "this", "it",
    "he", "she", "they", "we", "there", "here", "those", "these",
]

DANGLING_ENDINGS = [
    "and", "but", "because", "so", "or", "the", "a", "an", "to", "of", "in", "on", "at", "with", "for", "that",
    "which", "who", "when", "if", "like", "than", "as", "my", "your", "his", "her", "their", "our", "is", "was",
    "are", "were", "will", "would", "could", "should", "have", "has", "had", "i", "you", "we", "they",
]

STOPWORDS = {
    "a", "an", "the", "and", "or", "but", "if", "then", "so", "because", "as", "of", "to", "in", "on", "at", "by",
    "for", "with", "about", "against", "between", "into", "through", "during", "before", "after", "above", "below",
    "from", "up", "down", "out", "off", "over", "under", "again", "further", "once", "here", "there", "when", "where",
    "why", "how", "all", "any", "both", "each", "few", "more", "most", "other", "some", "such", "no", "nor", "not",
    "only", "own", "same", "than", "too", "very", "can", "will", "just", "don", "should", "now", "is", "are", "was",
    "were", "be", "been", "being", "have", "has", "had", "do", "does", "did", "doing", "would", "could", "might",
    "must", "shall", "may", "i", "me", "my", "myself", "we", "our", "ours", "you", "your", "yours", "he", "him",
    "his", "she", "her", "hers", "it", "its", "they", "them", "their", "theirs", "this", "that", "these", "those",
    "am", "what", "which", "who", "whom", "whos", "whats", "thats", "theres", "im", "youre", "we're", "theyre",
    "like", "really", "actually", "basically", "literally", "know", "think", "going", "get", "got", "go", "went",
    "say", "said", "one", "two", "well", "yeah", "yes", "okay", "ok", "right", "uh", "um", "hmm", "oh", "hey",
    "ones", "everything", "something", "anything", "nothing", "listening", "gonna", "wanna", "gotta", "tried",
    "check", "notes", "below", "next", "rest", "week", "today", "talk", "talked", "talking", "going", "guys",
}

# Extra simple stopwords for common non-English speech so hashtags/titles still work.
STOPWORDS_MULTI = {
    "que", "los", "las", "una", "uno", "por", "para", "con", "del", "esta", "este", "como", "pero", "muy", "mas",
    "más", "eso", "esto", "son", "fue", "ser", "hay", "todo", "nada", "cuando", "donde", "porque", "también",
    "le", "la", "les", "des", "une", "est", "sont", "pas", "dans", "pour", "avec", "qui", "quoi", "mais", "sur",
    "der", "die", "das", "und", "ist", "nicht", "ein", "eine", "mit", "von", "zu", "den", "dem", "sich", "auf",
    "ich", "du", "er", "sie", "es", "wir", "ihr", "was", "wie", "aber", "auch", "noch",
}

SENTENCE_END_RE = re.compile(r"[.!?。！？…]+[\"'”’)\]]*$")
QUESTION_RE = re.compile(r"[?？]\s*[\"'”’)\]]*$")
EXCLAIM_RE = re.compile(r"[!！]\s*[\"'”’)\]]*$")


@lru_cache(maxsize=512)
def _pattern(term: str) -> re.Pattern:
    # Phrase-aware, word-boundary match. Works for single words and short phrases.
    escaped = re.escape(term.lower()).replace(r"\ ", r"\s+")
    return re.compile(rf"(?<![\w]){escaped}(?![\w])", re.IGNORECASE)


def count_terms(text: str, terms: list[str] | tuple[str, ...]) -> int:
    if not text:
        return 0
    low = text.lower()
    total = 0
    for term in terms:
        if " " in term:
            total += len(_pattern(term).findall(low))
        else:
            total += len(_pattern(term).findall(low))
    return total


def matched_terms(text: str, terms: list[str] | tuple[str, ...]) -> list[str]:
    low = (text or "").lower()
    return [term for term in terms if _pattern(term).search(low)]


def is_stopword(word: str) -> bool:
    clean = re.sub(r"[^\w']", "", word.lower())
    return clean in STOPWORDS or clean in STOPWORDS_MULTI or len(clean) <= 1


def clean_word_token(token: str) -> str:
    """Strip outer punctuation for display/hashtags but keep inner apostrophes and hyphens."""
    return re.sub(r"^[^\w]+|[^\w]+$", "", token, flags=re.UNICODE)
