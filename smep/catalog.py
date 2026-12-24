"""Reference data for the fictional SMEP dataset: items, suppliers, people and project templates.

Everything here is invented for this portfolio project. Prices are rough BDT figures
chosen to look plausible, not real WFP prices.
"""

WAREHOUSE_NAME = "Maduchara Engineering Hub"

# item_id, name, unit, unit price (BDT), category
ITEMS = [
    ("IT-001", "Cement (50 kg bag)", "bag", 520, "material"),
    ("IT-002", "Bricks, first class", "1000 pcs", 9500, "material"),
    ("IT-003", "Sand, coarse", "m3", 1400, "material"),
    ("IT-004", "Stone chips", "m3", 4200, "material"),
    ("IT-005", "Gabion box (2 x 1 x 1 m)", "pcs", 3800, "material"),
    ("IT-006", "Geo-bag (250 kg)", "pcs", 95, "material"),
    ("IT-007", "Bamboo pole (6 m)", "pcs", 220, "material"),
    ("IT-008", "Reinforcement steel", "kg", 78, "material"),
    ("IT-009", "RCC culvert pipe (900 mm)", "m", 6800, "material"),
    ("IT-010", "Sandbag", "pcs", 35, "material"),
    ("IT-011", "Geotextile fabric", "m2", 140, "material"),
    ("IT-012", "Brick chips", "m3", 2600, "material"),
    ("LAB-001", "Labour, unskilled", "man-day", 600, "labour"),
    ("LAB-002", "Labour, skilled (mason)", "man-day", 900, "labour"),
    ("MCH-EXC", "Excavator", "machine-day", 18000, "machinery"),
    ("MCH-ROL", "Roller", "machine-day", 12000, "machinery"),
    ("MCH-DOZ", "Bulldozer", "machine-day", 22000, "machinery"),
    ("MCH-GRD", "Grader", "machine-day", 20000, "machinery"),
    ("MCH-TRT", "Tractor trailer", "machine-day", 6000, "machinery"),
]

# Warehouse minimum stock levels (materials only), in item units
MIN_LEVELS = {
    "IT-001": 400, "IT-002": 25, "IT-003": 60, "IT-004": 60, "IT-005": 60,
    "IT-006": 1500, "IT-007": 300, "IT-008": 1500, "IT-009": 20, "IT-010": 1000,
    "IT-011": 600, "IT-012": 60,
}

SUPPLIERS = [
    ("SUP-01", "Karnaphuli Builders Supply Ltd", "sales@karnaphuli.example", "+880 1700 000101", "Abdul Karim"),
    ("SUP-02", "Teknaf Stone and Aggregates", "orders@teknafstone.example", "+880 1700 000102", "Nasrin Sultana"),
    ("SUP-03", "Chattogram Steel Traders", "info@ctgsteel.example", "+880 1700 000103", "Rafiqul Islam"),
    ("SUP-04", "Bay Geo-Textiles Co.", "contact@baygeo.example", "+880 1700 000104", "Farhana Begum"),
    ("SUP-05", "Ukhia Brick Fields", "bricks@ukhiabf.example", "+880 1700 000105", "Jamal Uddin"),
    ("SUP-06", "Coastal Precast Concrete", "sales@coastalprecast.example", "+880 1700 000106", "Shirin Akter"),
]

BUDGET_CODES = [
    ("BC-2019-ENG-01", "Drainage and flood mitigation"),
    ("BC-2019-ENG-02", "Vehicle access maintenance"),
    ("BC-2019-ENG-03", "Site preparation"),
    ("BC-2019-ENG-04", "Materials pre-positioning"),
]

# name, role
USERS = [
    ("Tanvir Ahmed", "admin"),
    ("Mahmudur Rahman", "project_engineer"),
    ("Sabrina Chowdhury", "project_engineer"),
    ("Kamrul Hasan", "project_engineer"),
    ("Nusrat Jahan", "project_engineer"),
    ("Arif Hossain", "construction_engineer"),
    ("Mitu Akter", "construction_engineer"),
    ("Sohel Rana", "construction_engineer"),
    ("Taslima Khatun", "construction_engineer"),
    ("Imran Kabir", "construction_engineer"),
    ("Rumana Parvin", "construction_engineer"),
    ("Zahid Hasan", "construction_engineer"),
    ("Shapla Das", "construction_engineer"),
    ("Habibur Rahman", "construction_engineer"),
    ("Lima Begum", "construction_engineer"),
    ("Monir Hossain", "supply_chain"),
    ("Rehana Akter", "supply_chain"),
    ("Delwar Hossain", "warehouse"),
    ("Popy Sarkar", "warehouse"),
]

# Project templates follow SMEP's main lines of work.
# Each activity: name, unit, base planned quantity, resource use per unit {item_id: qty per unit}
TEMPLATES = {
    "drainage": {
        "title": "Primary drainage channel clearing",
        "budget_code": "BC-2019-ENG-01",
        "activities": [
            ("Channel excavation", "m3", 1200, {"LAB-001": 0.5, "MCH-EXC": 0.015}),
            ("Gabion wall installation", "m", 300, {"IT-005": 1.0, "IT-004": 1.0, "LAB-001": 1.2, "LAB-002": 0.3}),
            ("Geo-bag slope protection", "m2", 800, {"IT-006": 2.0, "IT-010": 0.5, "LAB-001": 0.3}),
            ("Site clean-up", "m2", 2000, {"LAB-001": 0.02}),
        ],
    },
    "road": {
        "title": "Access road rehabilitation (brick-paved)",
        "budget_code": "BC-2019-ENG-02",
        "activities": [
            ("Earthwork and levelling", "m3", 900, {"LAB-001": 0.3, "MCH-GRD": 0.004, "MCH-ROL": 0.004}),
            ("Brick chip sub-base", "m3", 450, {"IT-012": 1.0, "MCH-ROL": 0.01, "LAB-001": 0.4}),
            ("Herringbone brick paving", "m2", 3000, {"IT-002": 0.045, "IT-003": 0.05, "LAB-002": 0.08, "LAB-001": 0.15}),
            ("Edge strip", "m", 1000, {"IT-002": 0.01, "IT-001": 0.1, "IT-003": 0.01, "LAB-002": 0.05}),
        ],
    },
    "culvert": {
        "title": "Culvert and crossing repair",
        "budget_code": "BC-2019-ENG-02",
        "activities": [
            ("Excavation", "m3", 400, {"LAB-001": 0.6, "MCH-EXC": 0.01}),
            ("Culvert pipe laying", "m", 60, {"IT-009": 1.0, "IT-001": 1.5, "IT-003": 0.1, "IT-004": 0.15, "LAB-002": 0.5, "LAB-001": 1.0}),
            ("Reinforced concrete headwall", "m3", 40, {"IT-001": 7.0, "IT-003": 0.45, "IT-004": 0.9, "IT-008": 80, "LAB-002": 2.0, "LAB-001": 3.0}),
            ("Backfill and compaction", "m3", 300, {"LAB-001": 0.4, "MCH-ROL": 0.01}),
        ],
    },
    "siteprep": {
        "title": "Site preparation and slope stabilisation",
        "budget_code": "BC-2019-ENG-03",
        "activities": [
            ("Land clearing", "m2", 8000, {"LAB-001": 0.01, "MCH-DOZ": 0.0004}),
            ("Cut and fill", "m3", 2500, {"MCH-DOZ": 0.006, "MCH-EXC": 0.004, "MCH-TRT": 0.01, "LAB-001": 0.1}),
            ("Slope stabilisation (bamboo and geotextile)", "m2", 1500, {"IT-007": 0.5, "IT-011": 1.1, "IT-006": 0.5, "LAB-001": 0.2}),
            ("Compaction", "m2", 6000, {"MCH-ROL": 0.0015}),
        ],
    },
}

# 14 projects: (template, camp number, size factor, start offset in days, duration in days)
PROJECT_PLAN = [
    ("drainage", 14, 1.0, 0, 70),
    ("road", 4, 0.8, 5, 84),
    ("culvert", 22, 1.0, 12, 56),
    ("siteprep", 27, 0.9, 20, 63),
    ("drainage", 9, 1.2, 30, 77),
    ("road", 18, 1.0, 38, 91),
    ("culvert", 1, 0.7, 45, 49),
    ("siteprep", 31, 1.1, 55, 70),
    ("drainage", 26, 0.8, 70, 63),
    ("road", 11, 0.9, 85, 84),
    ("culvert", 16, 1.1, 95, 56),
    ("drainage", 6, 1.0, 110, 70),
    ("siteprep", 3, 0.8, 125, 63),
    ("culvert", 29, 0.9, 136, 56),
]

DIARY_NOTES = [
    "Work went to plan.",
    "Rain in the afternoon slowed progress.",
    "Waterlogging on part of the site; pumped out before work started.",
    "Machine arrived late from the hub.",
    "Community volunteers helped clear debris.",
    "Waiting for materials on part of the work.",
    "Inspection by project engineer, no issues raised.",
    "Access to site blocked for two hours by traffic.",
]
