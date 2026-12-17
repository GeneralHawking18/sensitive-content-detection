# Sensitive Content Analysis

Group project (Group 4) from a course at **Hanoi University of Science and Technology (HUST)**.

The pipeline crawls English web text, annotates it by hand, and trains classifiers that flag **sensitive content** in five classes: `insult`, `politics`, `religion`, `terrorism` and `neutral`. A Telegram bot then serves a fine-tuned BERT classifier so users can check their own text.

## Pipeline

1. **Crawling** (`crawler/`). Scrapy spiders, with Splash and Selenium for pages that need JavaScript, collect posts and comments from these sources:

   | Class | Source |
   |---|---|
   | insult | Reddit r/RoastMe (comments) |
   | politics | NBC News – Politics |
   | religion | Reddit r/DebateReligion |
   | terrorism | Reddit r/terrorism |
   | psychology (crawled, not used for the final labels) | The Mirror – suicide / autism topics |

   `crawler/utils.py` turns the crawled JSON into one text file per document (`data/raw/<class>/`). It then strips HTML and splits each document into sentence-level samples (`data/processed/labelling/<class>.txt`).
2. **Annotation** (`labeling/`). Samples were labelled by hand, in batches, in `text_classification.ipynb`, after removing duplicates (`prep_remove_duplicates.ipynb`). A sample can receive several labels.
3. **Dataset build** (`labeling/data_split.py`). The labels are converted to single-label samples, a `neutral` class is added and `psychology` is dropped. The data is split 60/40 into `data/processed/modelling/sensitive_{train,test}.json`: **1,532 training and 1,019 test samples** in 5 classes.
4. **Storage** (`data/database/`). This holds a MongoDB Atlas helper and a small FastAPI + PyMongo CRUD service.
5. **Augmentation** (`source/augment.py`). This uses back-translation (EN→DE→EN with WMT19 models) and contextual GPT-2 sentence augmentation via `nlpaug`.
6. **Modelling.** See the table below.
7. **Demo bot** (`source/bot.py`). This Telegram bot (pyTelegramBotAPI) splits the user's text into sentences and returns a label and a probability for each sentence, using the fine-tuned BERT model in `source/infer.py`.

## Models and results

All models were evaluated on the same 1,019-sample test set. Every number below comes from output saved in the notebooks; no other runs are reported.

| Model | Where | Test accuracy | Test F1 |
|---|---|---|---|
| TF-IDF + Random Forest | `source/TFIDF_RandomForest/TFIDF_RandomForest.ipynb` | 0.70 | 0.71 (macro) |
| BiLSTM + GloVe Twitter-200d (Keras) | `source/lstm.ipynb` | 0.71 | 0.69 |
| FNet encoder (`keras-nlp`) | `source/fnetencoder.ipynb` | 0.54 | 0.42 |
| XLM-RoBERTa-base (torchtext, Kaggle P100) | `xlm-roberta/` | 0.767 | 0.772 (macro), 0.765 (weighted) |
| BERT-base + CE / SupCon / Dual contrastive loss | `source/main.py`, `source/infer.py` | not recorded | not recorded |

- The XLM-R numbers are the best values over 500 training epochs, each measured on the test set, so they are optimistic. The plots are in `xlm-roberta/results.zip`, and the notebook versions are described in `xlm-roberta/README.txt`.
- The Keras F1 for the LSTM and FNet models is a batch-wise custom metric, so it is not directly comparable with scikit-learn's macro-F1.

## Repository structure

```
.
├── crawler/                      # Scrapy project
│   ├── crawler/spiders/          # spiders per class + crawled *.json output
│   └── utils.py                  # JSON → raw txt → sentence-level samples
├── data/
│   ├── raw/<class>/*.txt         # one file per crawled document
│   ├── processed/labelling/      # sentence-level text to annotate
│   ├── processed/modelling/      # labelled data + sensitive_{train,test}.json
│   └── database/                 # MongoDB helper + FastAPI CRUD service
├── labeling/                     # annotation notebooks, labelled JSON, data_split.py
├── source/                       # PyTorch BERT classifier (adapted from DualCL), bot, notebooks
│   ├── main.py / infer.py / bot.py / augment.py
│   ├── data/                     # sensitive_* data + benchmark datasets bundled with DualCL
│   ├── active-learning/          # DualCL + active-learning query strategies (from DeepAL)
│   ├── TFIDF_RandomForest/, lstm.ipynb, fnetencoder.ipynb
├── xlm-roberta/                  # Kaggle notebooks for the XLM-R model + results.zip
├── visualization.ipynb           # dataset statistics, length distributions, word clouds
├── idea/                         # early planning notes
└── requirements.txt
```

## Setup

```bash
python -m venv .venv && source .venv/bin/activate   # Python 3.9
pip install -r requirements.txt
cp .env.example .env    # then fill in your own keys, and export them in your shell
```

No credentials are stored in the repository; everything is read from environment variables:

| Variable | Used by |
|---|---|
| `SCRAPEOPS_API_KEY` | `crawler/crawler/spiders/test_scrapeops.py` |
| `MONGODB_URI` | `data/database/utils.py` |
| `USER_NAME`, `PASSWORD`, `DB_NAME` | `data/database/pymongo-fastapi-crud/.env`; see the `.env.example` in that folder |
| `BOT_TOKEN` | `source/bot.py` |
| `SAVE_MODEL` | `source/main.py` (writes `best_model.mdl`), `source/infer.py` (loads it) |
| `MAIN_DIR` | `source/augment.py` |

## How to run

```bash
# Crawl a class (see the prerequisites below)
cd crawler && scrapy crawl politics -O crawler/spiders/politics.json
python utils.py --class_name politics --spider_type scrapy

# Train the BERT classifier on the sensitive-content dataset
cd source
mkdir -p checkpoints && export SAVE_MODEL=$PWD/checkpoints
python main.py --dataset sensitive --model_name bert --method dualcl   # or ce / scl

# Run the Telegram bot with the trained model (use the same --method as in training)
export BOT_TOKEN=...
python bot.py --dataset sensitive --method dualcl
```

Prerequisites for crawling:

- Scrapy imports every spider module at startup. As a result, any `scrapy crawl` command needs `SCRAPEOPS_API_KEY` set, and any value works if you don't use that spider.
- At import time, the Reddit/Mirror spiders (`insult`, `religion`, `terrorism`, `psychology`, `philosophy`) start a virtual display (`pyvirtualdisplay`, which needs Xvfb) and launch Chrome. They expect a chromedriver at a hard-coded path (`/home/xps/.../crawler/chromedriver`). You need Linux with Xvfb, Google Chrome and a matching [chromedriver](https://googlechromelabs.github.io/chrome-for-testing/), and you must edit that path.
- Spiders that use Splash need a Splash server on `localhost:8050`, for example `docker run -p 8050:8050 scrapinghub/splash`.

Other scripts also contain absolute paths from the original development machine, such as `/home/xps/...` in `crawler/utils.py` and `labeling/data_split.py`. Adjust them before running. The XLM-R and FNet notebooks were written for Kaggle (`/kaggle/input/...`).

## Credits

- Course group project at Hanoi University of Science and Technology. It was developed in the group's shared repository `baochi0212/data-science-e10`; this repository is a snapshot of it, published by Hoang Anh Chung ([@GeneralHawking18](https://github.com/GeneralHawking18)).
- The XLM-R notebooks were published on Kaggle by `htnminh`.
- `source/` adapts [DualCL](https://github.com/hiyouga/Dual-Contrastive-Learning) (MIT, © 2022 hoshi-hiyouga; see `source/LICENSE`).
- `source/active-learning/query_strategies` adapts DeepAL (MIT, © 2021 Natural Language Processing @UCLA; see `source/active-learning/LICENSE`).
