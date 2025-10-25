import os
import requests
from django.shortcuts import render
from django.conf import settings
from dotenv import load_dotenv
import fitz  # PyMuPDF

load_dotenv()

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-pro")
GEMINI_API_URL = f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent?key={GEMINI_API_KEY}"


def extract_text_from_pdf(file_path):
    text = ""
    with fitz.open(file_path) as pdf:
        for page in pdf:
            text += page.get_text()
    return text.strip()


def extract_invoice_details_with_gemini(text):
    headers = {"Content-Type": "application/json"}

    # ⚡ Correct payload structure for Gemini
    payload = {
        "contents": [
            {
                "role": "user",
                "parts": [
                    {
                        "text": f"""
You are an assistant that extracts key invoice details accurately.
Extract the following fields from this invoice text:
Invoice Date, Invoice Number, Amount, and Due Date.

Invoice Text:
{text}
"""
                    }
                ]
            }
        ]
    }

    try:
        response = requests.post(GEMINI_API_URL, headers=headers, json=payload, timeout=30)
        if response.status_code != 200:
            print("Gemini API returned error:")
            print("Status Code:", response.status_code)
            try:
                print("Response Body:", response.json())
            except Exception:
                print("Response Body (raw):", response.text)
            return {"invoice_date": "-", "invoice_number": "-", "amount": "-", "due_date": "-"}

        result = response.json()

        # Extract the text from 'contents' → 'parts' recursively
        def find_text(obj):
            if isinstance(obj, dict):
                for k, v in obj.items():
                    if k == "text" and isinstance(v, str):
                        return v
                    res = find_text(v)
                    if res:
                        return res
            if isinstance(obj, list):
                for item in obj:
                    res = find_text(item)
                    if res:
                        return res
            return None

        message = find_text(result) or ""

        # Basic parsing
        data = {
            "invoice_date": find_field(message, ["date", "invoice date"]),
            "invoice_number": find_field(message, ["invoice number", "number"]),
            "amount": find_field(message, ["amount", "total"]),
            "due_date": find_field(message, ["due date"])
        }
        return data

    except requests.exceptions.RequestException as e:
        print("Request Exception:", e)
        return {"invoice_date": "-", "invoice_number": "-", "amount": "-", "due_date": "-"}
    except Exception as e:
        print("Unexpected error:", e)
        return {"invoice_date": "-", "invoice_number": "-", "amount": "-", "due_date": "-"}


def find_field(text, keywords):
    for key in keywords:
        for line in text.split("\n"):
            if key.lower() in line.lower():
                return line.split(":")[-1].strip()
    return "-"


def index(request):
    data = None
    if request.method == "POST" and request.FILES.get("invoice"):
        uploaded_file = request.FILES["invoice"]
        file_path = os.path.join(settings.BASE_DIR, "uploads", uploaded_file.name)

        os.makedirs(os.path.dirname(file_path), exist_ok=True)
        with open(file_path, "wb+") as dest:
            for chunk in uploaded_file.chunks():
                dest.write(chunk)

        if uploaded_file.name.endswith(".pdf"):
            text = extract_text_from_pdf(file_path)
        else:
            text = "The uploaded file is not a PDF."

        data = extract_invoice_details_with_gemini(text)

    return render(request, "index.html", {"data": data})
