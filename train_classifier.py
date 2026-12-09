"""Train the scam classifier (TF-IDF + Logistic Regression).
Data: data/seed_messages.csv (hand-written sample). If you download the public UCI SMS Spam
Collection and save it as data/sms_spam.csv (columns: label,text with ham/spam), it is added automatically.
"""
import os
import pandas as pd
import joblib
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import StratifiedKFold, cross_val_predict, train_test_split
from sklearn.metrics import classification_report, confusion_matrix
from sklearn.pipeline import make_pipeline, make_union
from redaction import redact

df = pd.read_csv("data/seed_messages.csv")
if os.path.exists("data/sms_spam.csv"):
    extra = pd.read_csv("data/sms_spam.csv", encoding="latin-1")
    extra = extra.iloc[:, :2]; extra.columns = ["label", "text"]
    extra["label"] = (extra["label"].str.lower() == "spam").astype(int)
    df = pd.concat([df, extra[["text", "label"]]], ignore_index=True)
    print("Added UCI SMS data:", len(extra))

df["clean"] = df["text"].astype(str).map(redact)
features = make_union(
    TfidfVectorizer(analyzer="word", ngram_range=(1, 2), lowercase=True, min_df=1),
    TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), lowercase=True, min_df=2),
)
model = make_pipeline(features, LogisticRegression(max_iter=2000, class_weight="balanced", C=3.0))

preds = cross_val_predict(model, df["clean"], df["label"], cv=StratifiedKFold(5, shuffle=True, random_state=1))
print("5-fold cross-validation on", len(df), "messages")
print(classification_report(df["label"], preds, target_names=["legit", "scam"], digits=3))
print("Confusion matrix [legit, scam]:\n", confusion_matrix(df["label"], preds))

model.fit(df["clean"], df["label"])
os.makedirs("models", exist_ok=True)
joblib.dump(model, "models/scam_classifier.joblib")
print("Saved models/scam_classifier.joblib")
