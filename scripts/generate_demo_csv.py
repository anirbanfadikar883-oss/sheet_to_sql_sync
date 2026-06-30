import os
import csv
import random

def generate_demo_csv():
    # Candidates column headers
    headers = [
        "candidate_id", "full_name", "phone", "email", 
        "status", "recruiter", "interview_date", "remarks"
    ]
    
    first_names = [
        "Aarav", "Aditya", "Amit", "Ananya", "Arjun", "Deepak", "Divya", "Ganesh", 
        "Ishaan", "Karan", "Kavita", "Manish", "Neha", "Pooja", "Pranav", "Rajesh", 
        "Rohan", "Sanjay", "Shalini", "Sunita", "Vikram", "Yash", "Sneha", "Rahul",
        "Priya", "Kiran", "Vijay", "Anita", "Ravi", "Ritu", "Alok", "Nikhil"
    ]
    
    last_names = [
        "Sharma", "Verma", "Patel", "Iyer", "Kumar", "Gupta", "Mehta", "Singh", 
        "Joshi", "Nair", "Reddy", "Rao", "Das", "Mukherjee", "Choudhury", "Bose",
        "Pillai", "Mishra", "Pandey", "Deshmukh", "Kulkarni", "Sen", "Roy"
    ]
    
    statuses = ["Screening", "Interview Scheduled", "Offer Made", "Rejected", "Lineup"]
    recruiters = ["Priya", "Rahul", "Sneha"]
    remarks_options = [
        "Excellent communication skills.",
        "Technical round pending.",
        "CTC expectations out of budget, negotiating.",
        "Rescheduled interview for next Tuesday.",
        "Strong Python background.",
        "Lacks production experience.",
        "Good fit for junior developer role.",
        "Need second technical opinion.",
        "Offered signed, joining next month.",
        "No-show for interview."
    ]

    demo_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "demo_data")
    os.makedirs(demo_dir, exist_ok=True)
    csv_path = os.path.join(demo_dir, "candidates_demo.csv")

    rows = []
    # Generate 50 candidate records
    for i in range(1, 51):
        candidate_id = f"CAN{1000 + i}"
        fn = random.choice(first_names)
        ln = random.choice(last_names)
        full_name = f"{fn} {ln}"
        
        # Indian mobile number starting with 9
        phone = f"9{random.randint(100000000, 999999999)}"
        email = f"{fn.lower()}.{ln.lower()}{random.randint(10, 99)}@example.com"
        status = random.choice(statuses)
        recruiter = random.choice(recruiters)
        interview_date = f"2026-07-{random.randint(1, 28):02d}"
        remarks = random.choice(remarks_options) if random.random() > 0.1 else ""
        
        rows.append([
            candidate_id, full_name, phone, email, 
            status, recruiter, interview_date, remarks
        ])

    with open(csv_path, mode="w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(headers)
        writer.writerows(rows)
        
    print(f"Successfully generated 50 mock candidate rows in '{csv_path}'.")

if __name__ == "__main__":
    generate_demo_csv()
