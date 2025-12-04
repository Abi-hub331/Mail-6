import base64
from fastapi.responses import FileResponse
import httpx
import pandas as pd
from fastapi import FastAPI, UploadFile, File

app = FastAPI()

# Path to your Excel file
EXCEL_PATH = "Onboard.xlsx"
df = pd.read_excel(EXCEL_PATH)

# Power Automate Flow URL
POWER_AUTOMATE_URL = "https://default207c3e3271154ed38a5522f7edb77d.c9.environment.api.powerplatform.com:443/powerautomate/automations/direct/workflows/c2f7ede95c544112a88fcd45820ec73f/triggers/manual/paths/invoke?api-version=1&sp=%2Ftriggers%2Fmanual%2Frun&sv=1.0&sig=KlVpGCbYA7simZmQo2IC4JgF9R9OpiD1NO6bysp6cPw"


def get_candidate_details_from_filename(filename: str) -> dict | None:
    """
    Handle both filename formats:
    1. SRF_Candidate.pdf
    2. SRF_Part_Candidate.pdf
    Example: 134845_2_14200598 OR 134789_14005116
    """
    try:
        base_name = filename.rsplit(".", 1)[0]
        parts = base_name.split("_")

        # Case 1: SRF_Part_Candidate (3 parts)
        if len(parts) == 3:
            srf_number = f"{parts[0]}_{parts[1]}"
            candidate_number = parts[2]

        # Case 2: SRF_Candidate (2 parts)
        elif len(parts) == 2:
            srf_number = parts[0]
            candidate_number = parts[1]

        else:
            return None

        # Clean Excel columns to match strings
        df["SRF Number"] = df["SRF Number"].astype(str).str.strip()
        df["Candidate Number"] = df["Candidate Number"].astype(str).str.strip()

        # Search
        row = df[
            (df["SRF Number"] == srf_number)
            & (df["Candidate Number"] == candidate_number)
        ]

        if row.empty:
            print(f"No match found for SRF: {srf_number}, Candidate: {candidate_number}")
            return None

        return {
            "JoiningDate": str(row["Date of Joining"].values[0]),
            "ManagerName": row["Hiring Manager Name"].values[0],
            "EmployeeID": row["SRF Number"].values[0],
            "Designation": row["Designation"].values[0],
            "ProjectName": row["Project Name"].values[0],
        }

    except Exception as e:
        print(f"Error parsing: {e}")
        return None


def build_email(data: dict) -> dict:
    """Build professional welcome email using Excel + Power Automate details."""
    first_name = data.get("FirstName", "New Hire")
    full_name = data.get("FullName", "New Hire")
    manager_name = data.get("ManagerName", "Manager")

    subject = f"Introduction {full_name} - New {data.get("Designation", "NA")}"

    body = f"""Hi {manager_name},

I hope you're doing well.

I’m pleased to inform you that a new team member is joining your team. Below are the details:

Employee Details
· Name: {full_name}
· Employee ID: {data.get("EmployeeID", "NA")}
· Email ID: {data.get("EmailID", "NA")}
· Joining Date: {data.get("JoiningDate", "NA")}
· Designation: {data.get("Designation", "NA")}
· Location: {data.get("Location", "NA")}

Professional Background
{data.get("ProfessionalBackground", "Details not available.")}

Strengths & Interests
{data.get("StrengthsInterests", "Details not available.")}

Personal Side
{data.get("PersonalSide", "Details not available.")}

You can reach {first_name} at {data.get("EmailID", "NA")} to welcome.

Warm regards,
{data.get("YourName", "HR Team")}
{data.get("YourRole", "HR Manager")}
Zensar Technologies
"""
    return {"subject": subject, "body": body}


@app.get("/")
async def health_check():
    return {"status": "running"}


@app.get('/ui')
async def serve_ui():
    """Serve the UI HTML file at /ui"""
    return FileResponse('ui.html', media_type='text/html')


@app.post("/generate-welcome-email")
async def generate_welcome_email(file: UploadFile = File(...)):
    try:
        # Read file and encode
        content = await file.read()
        base64_file = base64.b64encode(content).decode("utf-8")

        # Get Excel details using filename
        excel_data = get_candidate_details_from_filename(file.filename)
        if not excel_data:
            return {"error": "Candidate not found in Excel"}

        # Send to Power Automate for resume parsing
        payload = {"filename": file.filename, "filecontent": base64_file}
        async with httpx.AsyncClient(timeout=120.0) as client:
            response = await client.post(
                POWER_AUTOMATE_URL,
                json=payload,
                headers={"Content-Type": "application/json"},
            )

        if response.status_code == 200:
            parsed = response.json()

            # Merge Excel + Power Automate data
            merged_data = {**excel_data, **parsed}

            # Add static HR signature
            merged_data["YourName"] = "HR Team"
            merged_data["YourRole"] = "HR Manager"

            # Build and return final email
            email = build_email(merged_data)
            return email

        else:
            return {
                "error": f"Power Automate returned {response.status_code}",
                "body": response.text,
            }

    except Exception as e:
        return {"error": f"Request failed: {str(e)}"}
