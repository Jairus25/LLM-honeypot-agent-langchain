"""Group obvious template variants before splitting the small laptop datasets."""
import re
import unicodedata
from scipy.sparse.csgraph import connected_components
from sklearn.feature_extraction.text import CountVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from sklearn.model_selection import StratifiedGroupKFold


def canonical(text):
    text = unicodedata.normalize('NFKC', text).casefold()
    text = re.sub(r'https?://\S+|www\.\S+', ' url ', text)
    return ' '.join(re.sub(r'\d+|[\W_]+', ' ', text).split()) or '<empty>'


def splits(texts, labels, folds, *, normalizer=None):
    # Connected components keep transitive template matches together.
    keys = [canonical(normalizer(x) if normalizer else x) for x in texts]
    chars = CountVectorizer(analyzer='char_wb', ngram_range=(3,4), binary=True)
    x = chars.fit_transform(keys)
    edges = cosine_similarity(x, dense_output=False)
    edges.data[edges.data < .70] = 0
    edges.eliminate_zeros()
    count, groups = connected_components(edges, directed=False)
    print(f"Validation: {len(keys)} examples, {count} template groups, {folds} folds")
    cv = StratifiedGroupKFold(n_splits=folds, shuffle=True, random_state=42)
    for train, test in cv.split(keys, labels, groups):
        if set(groups[train]) & set(groups[test]):
            raise ValueError("Overlapping validation groups")
        if any({labels[i] for i in part} != set(labels) for part in (train,test)):
            raise ValueError("Insufficient independent examples per class. Add examples or reduce folds.")
        yield train, test
