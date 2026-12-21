"""Keep one complete, audited thought for Telegram. Never cut a sentence mid-word."""
import re


def compact_reply(draft, incoming):
    if not draft or "[Ingress Log]" in draft:
        return draft
    text = " ".join(draft.split())
    if not text:
        return ""
    if len(text) <= 100 and len(text.split()) <= 14 and not re.search(r'[.!?] +',text):
        return text
    # Preserve refusals even if the rest of the draft is long.
    if re.search(r"\b(?:won't|cannot|can't|will not|refuse to) (?:share|send|pay|give|click)\b", text, re.I):
        return "I'd rather check this myself first."
    topic = set(re.findall(r'[a-z]{3,}', incoming.lower())) - {
        'the','that','your','you','please','and','this','have','been','has','are','for'}
    candidates = []
    for sentence in re.split(r'(?<=[.!?]) +',text):
        if not (3 <= len(sentence.split()) <= 14 and len(sentence) <= 100):
            continue
        if not sentence.endswith('?') or re.search(r"\d|https?://|@|\b(?:tommy|grandson|hearing aid|flip phone)\b",sentence,re.I):
            continue
        overlap = topic.intersection(re.findall(r'[a-z]{3,}',sentence.lower()))
        if overlap:
            candidates.append((len(overlap),sentence))
    if candidates:
        return max(candidates,key=lambda item:item[0])[1]
    if 'kyc' in topic:
        return "What's wrong with my KYC?"
    if topic & {'parcel','courier','delivery'}:
        return "Which parcel do you mean?"
    if 'account' in topic:
        return "What happened to my account?"
    return "Sorry, what do you mean?"
