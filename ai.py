"""Small AI helpers built with scikit-learn (TF-IDF based NLP)."""
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics.pairwise import cosine_similarity
from sklearn.pipeline import make_pipeline

# Sample training data. Add more lines to improve the predictions.
TRAINING = {
    "High": [
        "production server down urgent fix", "security patch for firewall",
        "database backup failure", "renew ssl certificate before expiry",
        "review privileged access permissions", "critical client issue pending",
        "live deployment deadline today", "payment system error",
    ],
    "Medium": [
        "complete module testing", "update api integration", "fix bug in report page",
        "configure new user laptop", "code review pending changes",
        "weekly server monitoring", "prepare database report", "migrate old files",
    ],
    "Low": [
        "update documentation", "clean up old folders", "write meeting notes",
        "change button colour in ui", "organise shared drive", "update team wiki page",
        "archive old emails", "format user guide",
    ],
}

texts = [t for items in TRAINING.values() for t in items]
labels = [label for label, items in TRAINING.items() for _ in items]
model = make_pipeline(TfidfVectorizer(ngram_range=(1, 2)), LogisticRegression(C=10))
model.fit(texts, labels)


def predict_priority(text):
    # Words the model has never seen give no signal, so use Medium.
    if model[0].transform([text]).nnz == 0:
        return "Medium"
    return str(model.predict([text])[0])


def rank_replacements(task_text, people):
    """Return (person, match %) pairs, best match between tasks and skills first."""
    if not people:
        return []
    corpus = [task_text] + [p["skills"] for p in people]
    try:
        matrix = TfidfVectorizer(stop_words="english").fit_transform(corpus)
    except ValueError:  # no usable words
        return [(p, 0) for p in people]
    scores = cosine_similarity(matrix[0:1], matrix[1:])[0]
    ranked = sorted(zip(people, scores), key=lambda pair: -pair[1])
    return [(person, round(float(score) * 100)) for person, score in ranked]
