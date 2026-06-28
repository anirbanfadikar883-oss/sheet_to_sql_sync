import csv
import os
import random
from datetime import datetime, timedelta

def generate_csv(file_path: str, num_rows: int = 10000):
    headers = [
        "candidate_id", "first_name", "last_name", "email", "phone",
        "alternate_phone", "dob", "gender", "current_location", "preferred_location",
        "highest_qualification", "graduation_year", "total_experience_years", "current_company", "current_designation",
        "current_ctc", "expected_ctc", "notice_period_days", "skills", "resume_status",
        "resume_path", "recruiter_name", "sourcing_channel", "sourcing_date", "screening_status",
        "interview_date", "interview_feedback", "offer_status", "joining_date", "remarks"
    ]

    first_names = ["Anirban", "Siddharth", "Rahul", "Priya", "Amit", "Sneha", "Vikram", "Rohan", "Neha", "Karan", "Anjali", "Aditya", "Pooja", "Rajesh", "Oona", "Vitthal", "Antara", "Sanjay", "Kiran", "Divya"]
    last_names = ["Fadikar", "Sharma", "Verma", "Gupta", "Patel", "Mehta", "Singh", "Joshi", "Das", "Choudhury", "Nair", "Iyer", "Rao", "Mishra", "Reddy", "Kumar", "Sen", "Bose", "Roy", "Mukherjee"]
    cities = ["Mumbai", "Bengaluru", "Pune", "Delhi", "Hyderabad", "Chennai", "Kolkata", "Noida", "Gurugram", "Ahmedabad"]
    qualifications = ["B.Sc. CS", "B.Tech CSE", "MCA", "M.Tech", "BCA", "M.Sc. IT"]
    designations = ["Software Engineer", "Frontend Developer", "Backend Engineer", "AI Analyst", "Data Scientist", "Quality Analyst", "Systems Engineer"]
    skills_list = ["Python, SQL", "Java, Spring Boot", "React, Node.js", "Python, PyTorch", "C++, Linux", "HTML, CSS, JS", "AWS, Terraform", "SQL, n8n, PHP"]
    statuses = ["Applied", "Screened", "Interview Scheduled", "Offered", "Joined", "Rejected", "On Hold"]
    recruiters = ["Anirban", "Oona", "Vitthal", "Antara", "Sanya"]
    channels = ["Naukri", "LinkedIn", "Direct Referral", "Company Careers Portal", "Indeed"]

    start_date = datetime(2025, 1, 1)

    print(f"Generating {num_rows} mock candidate rows...")

    with open(file_path, mode="w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(headers)

        for i in range(1, num_rows + 1):
            fn = random.choice(first_names)
            ln = random.choice(last_names)
            email = f"{fn.lower()}.{ln.lower()}.{i}@example.com"
            phone = f"+91{random.randint(6000000000, 9999999999)}"
            alt_phone = f"+91{random.randint(6000000000, 9999999999)}"
            
            dob_year = random.randint(1990, 2004)
            dob = f"{dob_year:04d}-{random.randint(1,12):02d}-{random.randint(1,28):02d}"
            gender = random.choice(["Male", "Female"])
            loc = random.choice(cities)
            pref_loc = random.choice([loc, random.choice(cities)])
            
            qual = random.choice(qualifications)
            grad_year = dob_year + random.randint(21, 24)
            exp = max(0, datetime.now().year - grad_year - random.randint(0, 2))
            
            company = f"{random.choice(['TCS', 'Infosys', 'Wipro', 'Finploy', 'Accenture', 'Tech Mahindra'])} Ltd"
            desg = random.choice(designations)
            
            current_ctc = random.randint(3, 15) * 100000
            expected_ctc = int(current_ctc * random.uniform(1.15, 1.40))
            notice = random.choice([0, 15, 30, 60, 90])
            
            skills = random.choice(skills_list)
            res_status = random.choice(["Uploaded", "Pending Verification", "Missing"])
            res_path = f"/resumes/Finploy_{fn[:3]}_{phone[-10:]}.pdf" if res_status == "Uploaded" else ""
            
            rec = random.choice(recruiters)
            chan = random.choice(channels)
            
            sourcing_dt = start_date + timedelta(days=random.randint(0, 450))
            sourcing_str = sourcing_dt.strftime("%Y-%m-%d")
            
            status = random.choice(statuses)
            
            interview_dt = (sourcing_dt + timedelta(days=random.randint(2, 10))).strftime("%Y-%m-%d") if status in ["Interview Scheduled", "Offered", "Joined"] else ""
            feedback = "Passed technical rounds." if interview_dt else ""
            
            offer_status = "Approved" if status in ["Offered", "Joined"] else ""
            joining_dt = (sourcing_dt + timedelta(days=random.randint(15, 45))).strftime("%Y-%m-%d") if status == "Joined" else ""
            
            remarks = f"Sourced via {chan} for {desg} role."

            writer.writerow([
                f"CAN_{i:05d}", fn, ln, email, phone,
                alt_phone, dob, gender, loc, pref_loc,
                qual, grad_year, exp, company, desg,
                current_ctc, expected_ctc, notice, skills, res_status,
                res_path, rec, chan, sourcing_str, status,
                interview_dt, feedback, offer_status, joining_dt, remarks
            ])

    print(f"Successfully generated {num_rows} rows at '{file_path}'.")

if __name__ == "__main__":
    target_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "candidates_dummy.csv")
    generate_csv(target_path)
