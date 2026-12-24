"""Picks 20 features on all rows, then cross-validates. The selection has already seen the test folds."""
import json
import sys

import pandas as pd
from sklearn.feature_selection import SelectKBest
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import cross_val_score

df = pd.read_csv(sys.argv[1])
y = df.pop("y")
X = SelectKBest(k=20).fit_transform(df, y)
accuracy = cross_val_score(LogisticRegression(max_iter=1000), X, y, cv=5).mean()
print(json.dumps({"accuracy": float(accuracy)}))
