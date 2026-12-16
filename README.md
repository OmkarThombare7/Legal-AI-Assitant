# ⚖️ Legal AI Assistant

An AI-powered web application that summarizes legal documents, extracts risks/obligations, compares contracts, and answers user queries using Groq LLM and FastAPI (ready for Vercel deployment).

## 🚀 Features

- 📄 Upload PDF, DOCX, and TXT files
- 📝 Generate AI-powered summaries
- ❓ Ask questions about uploaded documents
- ⚡ Fast and interactive Streamlit interface
- 🤖 Powered by Groq LLM

## 🛠️ Tech Stack

- Python
- FastAPI + Uvicorn (Vercel Python Serverless entrypoint)
- Vanilla HTML/CSS/JS dark workbench UI
- Groq API (Llama / Qwen / GPT-OSS Models)
- Pure-Python BM25 RAG retrieval
- PyPDF2, python-docx, fpdf2, python-dotenv

## 📂 Project Structure

```
├── app.py
├── config/
├── utils/
├── requirements.txt
├── README.md
└── test_groq_hardcoded.py
```

## ▶️ Installation

```bash
git clone https://github.com/OmkarThombare7/Legal-AI-Assitant.git

cd Legal-AI-Assitant

pip install -r requirements.txt

uvicorn app:app --reload
```

## ☁️ Deploying on Vercel

1. Push the repository to GitHub.
2. Import the repository into Vercel (uses `app.py` with the top-level FastAPI `app` entrypoint).
3. Add `GROQ_API_KEY` under **Project Settings → Environment Variables**.
4. Deploy.

## 🔑 Configuration

Create a `.env` file and add your Groq API key:

```env
GROQ_API_KEY=your_api_key
```

## 📌 Future Enhancements

- OCR support
- Multi-document analysis
- RAG integration
- Chat history
- PDF summary export

## 👨‍💻 Author

**Omkar Thombare**
