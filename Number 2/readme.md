# Lion Parcel Data Engineer Assessment — Question 2

Dockerized FastAPI service for **image blur detection**, **AI image description** using an OpenAI-compatible Vision API (Helipod AI Gateway), and **image folder → CSV dataset generation**.

---

## Summary

This project implements:

1. **Blur Detection API (`POST /describe`)**
   - Accepts an `image_url` in JSON format.
   - Detects blur using OpenCV Laplacian variance.
   - If blurred → returns `{"result": "blur"}` without calling the LLM.
   - If not blurred → calls a Vision LLM and returns `{"result": "<description>"}`.

2. **CSV Dataset Generator (`POST /generate-csv` or `scripts/generate_csv.py`)**
   - Scans all images in `/app/images`.
   - Applies the same blur detection + LLM description logic.
   - Writes `output/image_dataset.csv` with detailed metadata:
     filename, URL, file size, dimensions, blur score, threshold, blurred flag, status, result, model, duration, timestamp.

3. **Dockerized with Persistent Volumes**
   - One-command build and run via Docker Compose.
   - Local host folders `./images` and `./output` are mounted as volumes.
   - Input images are served directly at `http://localhost/<filename>` to match the assessment example.

---

## Tech Stack

- **API:** FastAPI + Uvicorn
- **Blur Detection:** OpenCV 
- **Vision LLM:** OpenAI Python SDK configured for Helipod AI Gateway (`gpt-6-luna`) or OpenAI
- **HTTP Client:** httpx
- **Containerization:** Docker + Docker Compose
- **Storage:** Bind-mount volumes (`./images`, `./output`)

---

## How to use

1. **Run and build Docker**
   - Run Docker in local
   - In terminal run command `docker compose up -d --build`
   - Check if all container status running or not with command `docker compose ps`

2. **Test HTTP request via Postman**
   - Install and run postman
   - Enter URL `http://localhost/describe` with post method, choose tab `body`, and click raw option with json type with value
{"image_url": "http://localhost/your_blurred_image.jpg"} to request each every picture you want to identify.
   - To summarize all of pictures result in csv, input URL `http://localhost/generate-csv` with post method and it will gives response details for each picture and stored its details in csv file stored in local server with file csv in folder `output`
---

## Project Structure

```text
.
├── Dockerfile
├── docker-compose.yml
├── entrypoint.sh
├── requirements.txt
├── .env.example
├── .gitignore
├── README.md
├── app/
│   ├── __init__.py
│   ├── core.py          # Blur detection, LLM client, image fetching
│   ├── dataset.py       # Scan images folder -> CSV generation
│   └── main.py          # FastAPI endpoints + static serving
├── scripts/
│   └── generate_csv.py  # CLI wrapper for CSV generation
├── images/              # Input images (mounted to /app/images)
└── output/              # Generated CSV (mounted to /app/output)