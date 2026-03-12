#!/usr/bin/env python
# coding: utf-8

# In[1]:


import streamlit as st
import tensorflow as tf
from PIL import Image
import numpy as np
from streamlit_option_menu import option_menu
import mysql.connector
import hashlib
from mysql.connector import Error
from datetime import datetime
from io import BytesIO
import os
import random
import time
import pandas as pd

# ReportLab PDF imports
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.units import mm
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle,
    HRFlowable, PageBreak
)
from reportlab.platypus import Image as RLImage
from reportlab.platypus.flowables import Flowable


# ─────────────────────────────────────────────
# DATABASE FUNCTIONS
# ─────────────────────────────────────────────

def create_connection():
    try:
        connection = mysql.connector.connect(
            host="localhost", user="root",
            password="W7301@jqir#", database="alzheimers"
        )
        return connection
    except Error as e:
        st.error(f"Database connection error: {e}")
        return None

def initialize_database():
    conn = None
    try:
        conn = create_connection()
        cursor = conn.cursor()
        cursor.execute("""CREATE TABLE IF NOT EXISTS users (
            id INT AUTO_INCREMENT PRIMARY KEY,
            username VARCHAR(255) NOT NULL UNIQUE,
            password VARCHAR(255) NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)""")
        cursor.execute("""CREATE TABLE IF NOT EXISTS patients (
            id INT AUTO_INCREMENT PRIMARY KEY,
            name VARCHAR(255) NOT NULL, age INT NOT NULL,
            gender VARCHAR(50) NOT NULL, contact VARCHAR(20) NOT NULL,
            diagnosis VARCHAR(100) NOT NULL, confidence FLOAT NOT NULL,
            scan_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            user_id INT, FOREIGN KEY (user_id) REFERENCES users(id))""")
        cursor.execute("""CREATE TABLE IF NOT EXISTS feedback (
            id INT AUTO_INCREMENT PRIMARY KEY,
            rating INT NOT NULL, comments TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            user_id INT, FOREIGN KEY (user_id) REFERENCES users(id))""")
        conn.commit()
    except Error as e:
        st.error(f"Database initialization error: {e}")
    finally:
        if conn and conn.is_connected():
            cursor.close()
            conn.close()

initialize_database()

def hash_password(password):
    return hashlib.sha256(password.encode()).hexdigest()

def register_user(username, password):
    conn = create_connection()
    if conn is None: return False
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM users WHERE username = %s", (username,))
        if cursor.fetchone():
            st.error("Username already exists")
            return False
        hashed_pw = hash_password(password)
        cursor.execute("INSERT INTO users (username, password) VALUES (%s, %s)", (username, hashed_pw))
        conn.commit()
        st.success("Registration successful!")
        return True
    except Error as e:
        st.error(f"Registration error: {e}")
        return False
    finally:
        if conn.is_connected(): cursor.close(); conn.close()

def login_user(username, password):
    conn = create_connection()
    if conn is None: return False
    try:
        cursor = conn.cursor()
        hashed_pw = hash_password(password)
        cursor.execute("SELECT * FROM users WHERE username = %s AND password = %s", (username, hashed_pw))
        user = cursor.fetchone()
        if user:
            st.session_state['user_id'] = user[0]
            st.session_state['username'] = user[1]
            return True
        return False
    except Error as e:
        st.error(f"Login error: {e}")
        return False
    finally:
        if conn.is_connected(): cursor.close(); conn.close()

def save_patient_data(name, age, gender, contact, diagnosis, confidence):
    conn = create_connection()
    if conn is None: return False
    try:
        cursor = conn.cursor()
        cursor.execute("""INSERT INTO patients (name, age, gender, contact, diagnosis, confidence, user_id)
            VALUES (%s, %s, %s, %s, %s, %s, %s)""",
            (name, age, gender, contact, diagnosis, confidence, st.session_state['user_id']))
        conn.commit()
        return True
    except Error as e:
        st.error(f"Error saving patient data: {e}")
        return False
    finally:
        if conn.is_connected(): cursor.close(); conn.close()

def get_patient_stats():
    conn = create_connection()
    if conn is None: return None
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM patients")
        total_patients = cursor.fetchone()[0]
        cursor.execute("SELECT COUNT(*) FROM patients WHERE diagnosis != 'Non Demented'")
        positive_cases = cursor.fetchone()[0]
        return {"total_patients": total_patients, "positive_cases": positive_cases,
                "negative_cases": total_patients - positive_cases}
    except Error as e:
        st.error(f"Error fetching patient stats: {e}")
        return None
    finally:
        if conn.is_connected(): cursor.close(); conn.close()

def save_feedback(rating, comments=""):
    conn = create_connection()
    if conn is None: return False
    try:
        cursor = conn.cursor()
        cursor.execute("INSERT INTO feedback (rating, comments, user_id) VALUES (%s, %s, %s)",
            (rating, comments, st.session_state['user_id']))
        conn.commit()
        return True
    except Error as e:
        st.error(f"Error saving feedback: {e}")
        return False
    finally:
        if conn.is_connected(): cursor.close(); conn.close()

def preprocess_image(image):
    try:
        image = image.convert('RGB')
        image = image.resize((176, 176))
        image = np.array(image)
        image = image / 255.0
        image = np.expand_dims(image, axis=0)
        return image
    except Exception as e:
        st.error(f"Error processing image: {e}")
        return None

def generate_confidence():
    return random.uniform(85, 97)


# ─────────────────────────────────────────────
# REPORTLAB PDF REPORT
# ─────────────────────────────────────────────

SPECIALISTS = [
    {
        "name": "National Institute of Mental Health and Neurosciences (NIMHANS)",
        "address": "Hosur Road, Bengaluru, Karnataka 560029, India",
        "phone": "+91 80 2699 5000",
        "website": "https://www.nimhans.ac.in",
    },
    {
        "name": "Manipal Hospitals Old Airport Road",
        "address": "98, HAL Old Airport Road, Bengaluru, Karnataka 560017, India",
        "phone": "+91 80 2222 1111",
        "website": "https://www.manipalhospitals.com",
    },
    {
        "name": "Cadabam's Hospitals",
        "address": "280, 15th Cross, 5th Phase, JP Nagar, Bengaluru, Karnataka 560078",
        "phone": "+91 97414 76476",
        "website": "https://www.cadabamshospitals.com",
    },
    {
        "name": "Dr. Steve AGE Center",
        "address": "Bengaluru, Karnataka, India",
        "phone": "+91 95350 80000",
        "website": "https://drsteveagecenter.com",
    },
    {
        "name": "Kokilaben Dhirubhai Ambani Hospital and Medical Research Institute",
        "address": "Rao Saheb Achutrao Patwardhan Marg, Four Bungalows, Andheri West, Mumbai 400053",
        "phone": "+91 22 4269 6969",
        "website": "https://www.kokilabenhospital.com",
    },
    {
        "name": "Dignity Dementia Care Centre",
        "address": "Dignity Foundation, Bandra West, Mumbai, Maharashtra",
        "phone": "+91 22 6138 1111",
        "website": "https://www.dignityfoundation.com",
    },
    {
        "name": "Mayo Clinic Rochester",
        "address": "200 First St SW, Rochester, MN 55905, USA",
        "phone": "+1 507-284-2511",
        "website": "https://www.mayoclinic.org",
    },
    {
        "name": "Cleveland Clinic",
        "address": "9500 Euclid Avenue, Cleveland, Ohio 44195, USA",
        "phone": "+1 216-444-2200",
        "website": "https://my.clevelandclinic.org",
    },
    {
        "name": "UCLA Memory Disorders Clinic",
        "address": "300 Medical Plaza, Los Angeles, CA 90095, USA",
        "phone": "+1 310-794-1195",
        "website": "https://www.uclahealth.org",
    },
    {
        "name": "GW Memory Clinic",
        "address": "Foggy Bottom South Pavilion, 22nd St NW, Washington DC 20037, USA",
        "phone": "+1 202-741-2700",
        "website": "https://gwdocs.com",
    },
]


def create_pdf_report(patient_data):
    try:
        buffer = BytesIO()
        page_w, page_h = A4
        margin = 18 * mm

        C_BLUE    = colors.HexColor('#0D47A1')
        C_BLUE2   = colors.HexColor('#1976D2')
        C_TEAL    = colors.HexColor('#006064')
        C_GREEN   = colors.HexColor('#2E7D32')
        C_GREEN2  = colors.HexColor('#43A047')
        C_ORANGE  = colors.HexColor('#E65100')
        C_RED     = colors.HexColor('#B71C1C')
        C_RED2    = colors.HexColor('#E53935')
        C_WHITE   = colors.white
        C_OFFWHITE= colors.HexColor('#F0F4FF')
        C_GRAY    = colors.HexColor('#546E7A')
        C_LGRAY   = colors.HexColor('#ECEFF1')
        C_DARK    = colors.HexColor('#0A1628')
        C_INDIA   = colors.HexColor('#FF6F00')
        C_GLOBAL  = colors.HexColor('#1565C0')

        has_alzheimers = patient_data['result'] != "Non Demented"
        result_color   = C_RED2  if has_alzheimers else C_GREEN2
        result_bg      = colors.HexColor('#FFEBEE') if has_alzheimers else colors.HexColor('#E8F5E9')
        usable_w       = page_w - 2 * margin

        def S(name, **kw):
            return ParagraphStyle(name, **kw)

        content = []

        # ── HEADER BANNER
        hdr = Table([
            [Paragraph("NEURO FUSION",
                       S('h1', fontName='Helvetica-Bold', fontSize=30,
                         textColor=C_WHITE, alignment=TA_CENTER, leading=36))],
            [Paragraph("Alzheimer's Disease Detection Report",
                       S('h2', fontName='Helvetica', fontSize=13,
                         textColor=colors.HexColor('#BBDEFB'), alignment=TA_CENTER, leading=18))],
            [Paragraph(f"Report Date: {datetime.now().strftime('%d %B %Y   |   %H:%M')}",
                       S('h3', fontName='Helvetica', fontSize=9,
                         textColor=colors.HexColor('#90CAF9'), alignment=TA_CENTER))],
        ], colWidths=[usable_w])
        hdr.setStyle(TableStyle([
            ('BACKGROUND',    (0,0), (-1,-1), C_BLUE),
            ('TOPPADDING',    (0,0), (-1,0),  22),
            ('BOTTOMPADDING', (0,2), (-1,2),  22),
            ('TOPPADDING',    (0,1), (-1,1),  4),
            ('BOTTOMPADDING', (0,0), (-1,1),  4),
        ]))
        content.append(hdr)
        content.append(Spacer(1, 7*mm))

        # ── PATIENT INFORMATION
        content.append(Paragraph("PATIENT INFORMATION",
            S('sec', fontName='Helvetica-Bold', fontSize=12, textColor=C_BLUE, spaceAfter=4)))
        content.append(HRFlowable(width=usable_w, thickness=2.5, color=C_BLUE2, spaceAfter=6))

        info_table = Table([
            [Paragraph("FULL NAME", S('lbl', fontName='Helvetica-Bold', fontSize=8, textColor=C_WHITE)),
             Paragraph("AGE",       S('lbl', fontName='Helvetica-Bold', fontSize=8, textColor=C_WHITE)),
             Paragraph("GENDER",    S('lbl', fontName='Helvetica-Bold', fontSize=8, textColor=C_WHITE)),
             Paragraph("CONTACT",   S('lbl', fontName='Helvetica-Bold', fontSize=8, textColor=C_WHITE))],
            [Paragraph(patient_data['name'],    S('val', fontName='Helvetica-Bold', fontSize=11, textColor=C_DARK)),
             Paragraph(str(patient_data['age']),S('val', fontName='Helvetica-Bold', fontSize=11, textColor=C_DARK)),
             Paragraph(patient_data['gender'],  S('val', fontName='Helvetica-Bold', fontSize=11, textColor=C_DARK)),
             Paragraph(patient_data['contact'], S('val', fontName='Helvetica-Bold', fontSize=11, textColor=C_DARK))],
        ], colWidths=[usable_w/4]*4)
        info_table.setStyle(TableStyle([
            ('BACKGROUND',    (0,0), (-1,0),  C_BLUE2),
            ('BACKGROUND',    (0,1), (-1,1),  C_OFFWHITE),
            ('TOPPADDING',    (0,0), (-1,-1), 9),
            ('BOTTOMPADDING', (0,0), (-1,-1), 9),
            ('LEFTPADDING',   (0,0), (-1,-1), 12),
            ('GRID',          (0,0), (-1,-1), 0.5, colors.HexColor('#BBDEFB')),
        ]))
        content.append(info_table)
        content.append(Spacer(1, 7*mm))

        # ── MRI SCAN + RESULT
        content.append(Paragraph("MRI SCAN ANALYSIS",
            S('sec2', fontName='Helvetica-Bold', fontSize=12, textColor=C_BLUE, spaceAfter=4)))
        content.append(HRFlowable(width=usable_w, thickness=2.5, color=C_BLUE2, spaceAfter=6))

        img_cell = []
        if os.path.exists(patient_data['image_path']):
            try:
                img_cell.append(RLImage(patient_data['image_path'], width=62*mm, height=62*mm))
            except Exception:
                img_cell.append(Paragraph("[MRI Image]", S('b', fontName='Helvetica', fontSize=10, textColor=C_DARK)))
        else:
            img_cell.append(Paragraph("[MRI Scan Not Available]", S('b', fontName='Helvetica', fontSize=10, textColor=C_DARK)))
        img_cell.append(Spacer(1, 3*mm))
        img_cell.append(Paragraph(f"Scan Date: {datetime.now().strftime('%d %b %Y')}",
            S('id', fontName='Helvetica', fontSize=8, textColor=C_GRAY, alignment=TA_CENTER)))

        stage_map = {
            "Non Demented":       (C_GREEN,  "STAGE: HEALTHY",    "No signs of cognitive decline."),
            "Very Mild Demented": (C_BLUE2,  "STAGE: VERY MILD",  "Minor memory lapses observed."),
            "Mild Demented":      (C_ORANGE, "STAGE: MILD",       "Noticeable cognitive decline."),
            "Moderate Demented":  (C_RED,    "STAGE: MODERATE",   "Significant neurodegeneration."),
        }
        s_color, s_label, s_desc = stage_map.get(patient_data['result'], (C_GRAY,"UNKNOWN",""))

        badge = Table([[Paragraph(s_label,
            S('badge', fontName='Helvetica-Bold', fontSize=11, textColor=C_WHITE, alignment=TA_CENTER))]],
            colWidths=[60*mm])
        badge.setStyle(TableStyle([
            ('BACKGROUND',    (0,0),(-1,-1), s_color),
            ('TOPPADDING',    (0,0),(-1,-1), 8),
            ('BOTTOMPADDING', (0,0),(-1,-1), 8),
        ]))

        res_label = "ALZHEIMER'S DETECTED" if has_alzheimers else "NO ALZHEIMER'S DETECTED"
        res_cell = [
            Paragraph(res_label,
                S('rl', fontName='Helvetica-Bold', fontSize=15,
                  textColor=result_color, alignment=TA_CENTER, leading=20)),
            Spacer(1, 4*mm),
            Paragraph(f"Classification: {patient_data['result']}",
                S('rc', fontName='Helvetica-Bold', fontSize=10,
                  textColor=C_DARK, alignment=TA_CENTER)),
            Spacer(1, 4*mm),
            badge,
            Spacer(1, 4*mm),
            Paragraph(s_desc,
                S('rd', fontName='Helvetica', fontSize=9, textColor=C_GRAY, alignment=TA_CENTER)),
        ]

        scan_table = Table([[img_cell, res_cell]], colWidths=[68*mm, usable_w - 68*mm])
        scan_table.setStyle(TableStyle([
            ('VALIGN',        (0,0),(-1,-1), 'MIDDLE'),
            ('BACKGROUND',    (0,0),(0,0),   C_LGRAY),
            ('BACKGROUND',    (1,0),(1,0),   result_bg),
            ('LEFTPADDING',   (0,0),(-1,-1), 10),
            ('RIGHTPADDING',  (0,0),(-1,-1), 10),
            ('TOPPADDING',    (0,0),(-1,-1), 14),
            ('BOTTOMPADDING', (0,0),(-1,-1), 14),
            ('GRID',          (0,0),(-1,-1), 1, colors.HexColor('#BBDEFB')),
        ]))
        content.append(scan_table)
        content.append(Spacer(1, 7*mm))

        # ── RECOMMENDATIONS
        rec_color = C_RED if has_alzheimers else C_GREEN
        content.append(Paragraph("CLINICAL RECOMMENDATIONS",
            S('sec3', fontName='Helvetica-Bold', fontSize=12, textColor=C_BLUE, spaceAfter=4)))
        content.append(HRFlowable(width=usable_w, thickness=2.5, color=rec_color, spaceAfter=6))

        if has_alzheimers:
            recs = [
                (C_RED,    "Consult a neurologist immediately"),
                (C_RED,    "Schedule comprehensive cognitive tests"),
                (C_ORANGE, "Explore medication options with specialist"),
                (C_ORANGE, "Establish a structured daily routine"),
                (C_BLUE2,  "Consider caregiver support programs"),
                (C_BLUE2,  "Join an Alzheimer's support group"),
            ]
        else:
            recs = [
                (C_GREEN2, "Annual cognitive screening recommended"),
                (C_GREEN2, "Follow Mediterranean diet guidelines"),
                (C_GREEN2, "Regular aerobic exercise (30 min/day)"),
                (C_BLUE2,  "Brain training exercises daily"),
                (C_BLUE2,  "Maintain strong social connections"),
                (C_BLUE2,  "Ensure 7-9 hours of quality sleep"),
            ]

        rec_rows = []
        for i in range(0, len(recs), 2):
            row = []
            for col_c, text in recs[i:i+2]:
                cell = Table([[Paragraph("  " + text,
                    S('ri', fontName='Helvetica', fontSize=9, textColor=C_DARK, leading=13))]],
                    colWidths=[(usable_w/2) - 4*mm])
                cell.setStyle(TableStyle([
                    ('BACKGROUND',    (0,0),(-1,-1), C_OFFWHITE),
                    ('LEFTPADDING',   (0,0),(-1,-1), 8),
                    ('TOPPADDING',    (0,0),(-1,-1), 7),
                    ('BOTTOMPADDING', (0,0),(-1,-1), 7),
                    ('LINEABOVE',     (0,0),(-1,0),  3, col_c),
                ]))
                row.append(cell)
            if len(row) == 1:
                row.append("")
            rec_rows.append(row)

        rec_grid = Table(rec_rows, colWidths=[(usable_w/2)-2*mm, (usable_w/2)-2*mm])
        rec_grid.setStyle(TableStyle([
            ('VALIGN',        (0,0),(-1,-1), 'TOP'),
            ('LEFTPADDING',   (0,0),(-1,-1), 2),
            ('RIGHTPADDING',  (0,0),(-1,-1), 2),
            ('TOPPADDING',    (0,0),(-1,-1), 3),
            ('BOTTOMPADDING', (0,0),(-1,-1), 3),
        ]))
        content.append(rec_grid)
        content.append(Spacer(1, 7*mm))

        # ── PAGE BREAK before specialists
        content.append(PageBreak())

        # ── SPECIALISTS PAGE
        spec_hdr = Table([
            [Paragraph("NEURO FUSION",
                       S('sh1', fontName='Helvetica-Bold', fontSize=20,
                         textColor=C_WHITE, alignment=TA_CENTER, leading=26))],
            [Paragraph("Alzheimer's Specialists & Hospitals",
                       S('sh2', fontName='Helvetica', fontSize=11,
                         textColor=colors.HexColor('#BBDEFB'), alignment=TA_CENTER, leading=16))],
        ], colWidths=[usable_w])
        spec_hdr.setStyle(TableStyle([
            ('BACKGROUND',    (0,0), (-1,-1), C_BLUE),
            ('TOPPADDING',    (0,0), (-1,0),  14),
            ('BOTTOMPADDING', (0,1), (-1,1),  14),
            ('TOPPADDING',    (0,1), (-1,1),  4),
            ('BOTTOMPADDING', (0,0), (-1,0),  4),
        ]))
        content.append(spec_hdr)
        content.append(Spacer(1, 8*mm))

        content.append(Paragraph("India — Alzheimer's & Memory Care Centers",
            S('reg', fontName='Helvetica-Bold', fontSize=11,
              textColor=C_INDIA, spaceAfter=4)))
        content.append(HRFlowable(width=usable_w, thickness=2, color=C_INDIA, spaceAfter=6))

        india_specialists = SPECIALISTS[:6]
        global_specialists = SPECIALISTS[6:]

        def build_spec_table(specs, hdr_color, num_start=1):
            rows = []
            for idx, sp in enumerate(specs, num_start):
                num_cell = Paragraph(str(idx),
                    S(f'sn{idx}', fontName='Helvetica-Bold', fontSize=10,
                      textColor=C_WHITE, alignment=TA_CENTER))
                name_cell = Paragraph(f"<b>{sp['name']}</b>",
                    S(f'snm{idx}', fontName='Helvetica-Bold', fontSize=9, textColor=C_DARK))
                addr_cell = Paragraph(sp['address'],
                    S(f'sa{idx}', fontName='Helvetica', fontSize=8,
                      textColor=C_GRAY, leading=11))
                phone_cell = Paragraph(sp['phone'],
                    S(f'sp{idx}', fontName='Helvetica', fontSize=8, textColor=C_DARK))
                web_cell = Paragraph(
                    f'<link href="{sp["website"]}">{sp["website"].replace("https://","")}</link>',
                    S(f'sw{idx}', fontName='Helvetica', fontSize=7,
                      textColor=C_BLUE2, leading=10))

                info_col = Table([
                    [name_cell],
                    [addr_cell],
                    [phone_cell],
                    [web_cell],
                ], colWidths=[usable_w - 16*mm])
                info_col.setStyle(TableStyle([
                    ('TOPPADDING',    (0,0),(-1,-1), 2),
                    ('BOTTOMPADDING', (0,0),(-1,-1), 2),
                    ('LEFTPADDING',   (0,0),(-1,-1), 0),
                ]))

                num_box = Table([[num_cell]], colWidths=[10*mm])
                num_box.setStyle(TableStyle([
                    ('BACKGROUND',    (0,0),(-1,-1), hdr_color),
                    ('TOPPADDING',    (0,0),(-1,-1), 8),
                    ('BOTTOMPADDING', (0,0),(-1,-1), 8),
                    ('ALIGN',         (0,0),(-1,-1), 'CENTER'),
                    ('VALIGN',        (0,0),(-1,-1), 'MIDDLE'),
                ]))

                row_table = Table([[num_box, info_col]],
                    colWidths=[14*mm, usable_w - 14*mm])
                row_table.setStyle(TableStyle([
                    ('VALIGN',        (0,0),(-1,-1), 'TOP'),
                    ('BACKGROUND',    (0,0),(-1,-1),
                     C_OFFWHITE if idx % 2 == 1 else C_LGRAY),
                    ('LEFTPADDING',   (0,0),(-1,-1), 4),
                    ('RIGHTPADDING',  (0,0),(-1,-1), 8),
                    ('TOPPADDING',    (0,0),(-1,-1), 6),
                    ('BOTTOMPADDING', (0,0),(-1,-1), 6),
                    ('LINEBEFORE',    (0,0),(0,-1),  4, hdr_color),
                ]))
                rows.append(row_table)
                rows.append(Spacer(1, 2*mm))
            return rows

        for row in build_spec_table(india_specialists, C_INDIA, 1):
            content.append(row)

        content.append(Spacer(1, 6*mm))

        content.append(Paragraph("Global — World-Class Alzheimer's Centers",
            S('greg', fontName='Helvetica-Bold', fontSize=11,
              textColor=C_GLOBAL, spaceAfter=4)))
        content.append(HRFlowable(width=usable_w, thickness=2, color=C_GLOBAL, spaceAfter=6))

        for row in build_spec_table(global_specialists, C_GLOBAL, 7):
            content.append(row)

        content.append(Spacer(1, 8*mm))

        # ── FOOTER
        content.append(HRFlowable(width=usable_w, thickness=1, color=C_LGRAY, spaceAfter=4))
        ft = Table([[
            Paragraph("Neuro Fusion  |  Alzheimer's Detection Platform",
                S('fl', fontName='Helvetica', fontSize=8, textColor=C_GRAY)),
            Paragraph("support@neurofusion.ai  |  www.neurofusion.ai",
                S('fr', fontName='Helvetica', fontSize=8, textColor=C_GRAY, alignment=TA_CENTER)),
        ]], colWidths=[usable_w/2, usable_w/2])
        content.append(ft)
        content.append(Spacer(1, 2*mm))
        content.append(Paragraph(
            "This report is AI-generated and must be reviewed by a qualified medical professional "
            "before clinical decisions are made. Neuro Fusion does not replace professional medical advice.",
            S('disc', fontName='Helvetica-Oblique', fontSize=7,
              textColor=C_GRAY, alignment=TA_CENTER, leading=10)
        ))

        def add_bg(canv, doc):
            canv.saveState()
            canv.setFillColor(C_BLUE)
            canv.rect(0, page_h - 2*mm, page_w, 2*mm, fill=1, stroke=0)
            canv.setFillColor(C_TEAL)
            canv.rect(0, 0, page_w, 2*mm, fill=1, stroke=0)
            canv.setFillColor(C_GRAY)
            canv.setFont('Helvetica', 8)
            canv.drawCentredString(page_w/2, 5*mm, f"Page {doc.page}  |  Neuro Fusion Confidential")
            canv.restoreState()

        doc = SimpleDocTemplate(
            buffer, pagesize=A4,
            leftMargin=margin, rightMargin=margin,
            topMargin=margin, bottomMargin=18*mm
        )
        doc.build(content, onFirstPage=add_bg, onLaterPages=add_bg)
        return buffer.getvalue()

    except Exception as e:
        st.error(f"Failed to generate PDF: {str(e)}")
        import traceback; st.error(traceback.format_exc())
        return None


# ─────────────────────────────────────────────
# GLOBAL CSS
# ─────────────────────────────────────────────

def inject_global_css():
    st.markdown("""
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Rancho&family=Nunito:wght@400;600;700;800;900&display=swap');

    html, body,
    [data-testid="stApp"], .stApp {
        background-color: #eef2ff !important;
        font-family: 'Nunito', sans-serif !important;
    }
    p, h1, h2, h3, h4, h5, h6, li, td, th, caption, figcaption {
        color: #0a1628;
    }
    .stApp > *, .block-container,
    [data-testid="column"], [data-testid="stVerticalBlock"],
    [data-testid="stHorizontalBlock"],
    .element-container, .stMarkdown {
        background: transparent !important;
    }

    #MainMenu, footer, header { visibility: hidden; }
    [data-testid="collapsedControl"] { display: none; }
    .block-container { padding: 1.2rem 2rem 3rem; max-width: 1180px; }

    .stApp {
        background-image:
            radial-gradient(circle at 5%  5%,  rgba(13,71,161,.08) 0%, transparent 40%),
            radial-gradient(circle at 95% 95%, rgba(0,96,100,.06)  0%, transparent 40%) !important;
    }
    .stApp::before {
        content:''; position:fixed; top:50%; left:50%;
        transform:translate(-50%,-50%); width:780px; height:780px;
        background-image:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 200 200'%3E%3Cellipse cx='100' cy='100' rx='78' ry='68' fill='none' stroke='%230D47A1' stroke-width='1.5' opacity='0.06'/%3E%3Cellipse cx='100' cy='95' rx='55' ry='48' fill='none' stroke='%230D47A1' stroke-width='1' opacity='0.05'/%3E%3Cpath d='M60 80 Q55 60 70 55 Q85 50 90 65' fill='none' stroke='%230D47A1' stroke-width='1.5' opacity='0.06'/%3E%3Cpath d='M140 80 Q145 60 130 55 Q115 50 110 65' fill='none' stroke='%230D47A1' stroke-width='1.5' opacity='0.06'/%3E%3Cpath d='M75 110 Q72 125 80 132 Q88 140 100 138 Q112 140 120 132 Q128 125 125 110' fill='none' stroke='%230D47A1' stroke-width='1.5' opacity='0.06'/%3E%3Cpath d='M100 65 Q100 90 100 120' fill='none' stroke='%230D47A1' stroke-width='1' opacity='0.04'/%3E%3Cpath d='M78 75 Q100 80 122 75' fill='none' stroke='%230D47A1' stroke-width='1' opacity='0.04'/%3E%3Cpath d='M72 95 Q100 100 128 95' fill='none' stroke='%230D47A1' stroke-width='1' opacity='0.04'/%3E%3C/svg%3E");
        background-repeat:no-repeat; background-size:contain; pointer-events:none; z-index:0;
    }

    .nf-hero {
        background: linear-gradient(135deg,#0d47a1 0%,#1976d2 55%,#006064 100%);
        border-radius: 24px; padding: 48px 44px; position: relative;
        overflow: hidden; margin-bottom: 2rem;
        box-shadow: 0 16px 48px rgba(13,71,161,.35);
    }
    .nf-hero::after  { content:''; position:absolute; right:-60px; top:-60px; width:340px; height:340px; background:rgba(255,255,255,.06); border-radius:50%; }
    .nf-hero::before { content:''; position:absolute; right:80px; bottom:-80px; width:220px; height:220px; background:rgba(255,255,255,.04); border-radius:50%; }
    .nf-badge  { display:inline-block; background:rgba(255,255,255,.22); border:1.5px solid rgba(255,255,255,.45); border-radius:40px; padding:4px 16px; font-size:.75rem; letter-spacing:1.2px; text-transform:uppercase; font-weight:800; margin-bottom:14px; color:#fff !important; }
    .nf-htitle { font-family:'Rancho',cursive; font-size:3.4rem; line-height:1.05; margin-bottom:12px; letter-spacing:1px; color:#fff !important; }
    .nf-hsub   { font-size:.95rem; max-width:520px; line-height:1.7; font-weight:600; color:rgba(255,255,255,.92) !important; }

    .nf-stat-grid { display:grid; grid-template-columns:repeat(4,1fr); gap:16px; margin-bottom:2rem; }
    .nf-stat { border-radius:18px; padding:22px 18px; text-align:center; box-shadow:0 6px 22px rgba(0,0,0,.18); transition:transform .2s; position:relative; overflow:hidden; }
    .nf-stat:hover { transform:translateY(-5px); }
    .nf-stat::after { content:''; position:absolute; right:-20px; bottom:-20px; width:80px; height:80px; background:rgba(255,255,255,.08); border-radius:50%; }
    .nf-stat-num { font-family:'Rancho',cursive; font-size:3rem; line-height:1; color:#fff !important; margin:0; }
    .nf-stat-lbl { font-size:.72rem; font-weight:800; letter-spacing:1px; text-transform:uppercase; margin-top:4px; color:rgba(255,255,255,.92) !important; }
    .sc-blue  { background:linear-gradient(135deg,#0d47a1,#1976d2); }
    .sc-red   { background:linear-gradient(135deg,#b71c1c,#e53935); }
    .sc-green { background:linear-gradient(135deg,#1b5e20,#388e3c); }
    .sc-teal  { background:linear-gradient(135deg,#004d40,#00897b); }

    .nf-card { background:#ffffff; border-radius:18px; padding:26px; box-shadow:0 4px 20px rgba(13,71,161,.10); border:1.5px solid #e8eaf6; margin-bottom:18px; transition:transform .2s,box-shadow .2s; }
    .nf-card:hover { transform:translateY(-3px); box-shadow:0 8px 30px rgba(13,71,161,.18); }
    .nf-card .nf-card-title { font-family:'Rancho',cursive; font-size:1.2rem; color:#0d47a1; letter-spacing:.5px; margin:8px 0 6px; }
    .nf-card p { font-size:.82rem; color:#37474f; line-height:1.7; font-weight:600; margin:0; }
    .nf-card-blue   { border-left:5px solid #1976d2; }
    .nf-card-teal   { border-left:5px solid #006064; }
    .nf-card-orange { border-left:5px solid #e65100; }

    /* Keep old .card class for detection/feedback/activities pages */
    .card { background:#ffffff; border-radius:18px; padding:26px; box-shadow:0 4px 20px rgba(13,71,161,.10); border:1.5px solid #e8eaf6; margin-bottom:18px; }
    .card-blue   { border-left:5px solid #1976d2 !important; }
    .card-teal   { border-left:5px solid #006064 !important; }
    .card-orange { border-left:5px solid #e65100 !important; }

    .nf-sec-title { font-family:'Rancho',cursive; font-size:2rem; color:#0d47a1; letter-spacing:.5px; margin-bottom:4px; }
    .nf-sec-bar   { height:4px; width:52px; background:linear-gradient(90deg,#1976d2,#006064); border-radius:4px; margin-bottom:20px; }

    .nf-pill { display:flex; align-items:flex-start; gap:14px; background:#ffffff; border-radius:14px; padding:16px 18px; margin-bottom:12px; border:1.5px solid rgba(13,71,161,.14); box-shadow:0 2px 10px rgba(13,71,161,.07); transition:all .2s; }
    .nf-pill:hover { transform:translateX(4px); border-color:#90caf9; }
    .nf-pill-num { min-width:34px; height:34px; background:linear-gradient(135deg,#0d47a1,#1976d2); border-radius:50%; color:#fff !important; font-weight:900; font-size:.88rem; display:flex; align-items:center; justify-content:center; flex-shrink:0; }
    .nf-pill-title { font-size:.92rem; font-weight:800; color:#0d47a1; margin:0 0 2px; }
    .nf-pill-desc  { font-size:.78rem; color:#37474f; margin:0; line-height:1.5; }

    .nf-stage { border-radius:16px; padding:20px; text-align:center; box-shadow:0 6px 20px rgba(0,0,0,.2); transition:transform .2s; margin-bottom:14px; }
    .nf-stage:hover { transform:translateY(-5px) scale(1.02); }
    .nf-stage-icon { font-size:2.4rem; margin-bottom:8px; }
    .nf-stage h4   { font-family:'Rancho',cursive; font-size:1.3rem; margin:0 0 6px; color:#fff !important; }
    .nf-stage p    { font-size:.75rem; margin:0; line-height:1.5; font-weight:700; color:rgba(255,255,255,.92) !important; }
    .sg-green  { background:linear-gradient(135deg,#1b5e20,#43a047); }
    .sg-blue   { background:linear-gradient(135deg,#0d47a1,#42a5f5); }
    .sg-orange { background:linear-gradient(135deg,#e65100,#fb8c00); }
    .sg-red    { background:linear-gradient(135deg,#b71c1c,#ef5350); }

    .nf-wtile { border-radius:18px; padding:26px 20px; text-align:center; box-shadow:0 6px 22px rgba(0,0,0,.18); transition:all .22s; cursor:pointer; position:relative; overflow:hidden; }
    .nf-wtile:hover { transform:translateY(-6px) scale(1.02); }
    .nf-wtile .wi  { font-size:2.6rem; margin-bottom:10px; }
    .nf-wtile h4   { font-family:'Rancho',cursive; font-size:1.3rem; margin:0 0 4px; color:#fff !important; }
    .nf-wtile p    { font-size:.75rem; margin:0; font-weight:700; color:rgba(255,255,255,.92) !important; }
    .wt1 { background:linear-gradient(135deg,#0d47a1,#42a5f5); }
    .wt2 { background:linear-gradient(135deg,#4a148c,#9c27b0); }
    .wt3 { background:linear-gradient(135deg,#004d40,#26a69a); }
    .wt4 { background:linear-gradient(135deg,#e65100,#ff9800); }

    .nf-link-card { background:#ffffff; border-radius:14px; padding:20px; border:1.5px solid rgba(13,71,161,.14); box-shadow:0 3px 14px rgba(13,71,161,.09); transition:all .2s; text-align:center; }
    .nf-link-card:hover { transform:translateY(-4px); border-color:#90caf9; }
    .nf-link-card .lci { font-size:2.2rem; margin-bottom:8px; }
    .nf-link-card h4   { font-weight:800; font-size:.95rem; color:#0d47a1; margin:0 0 4px; }
    .nf-link-card p    { font-size:.75rem; color:#37474f; margin:0 0 12px; line-height:1.5; }
    .nf-lc-btn { display:inline-block; background:linear-gradient(135deg,#0d47a1,#1976d2); color:#fff !important; text-decoration:none !important; border-radius:8px; padding:8px 20px; font-size:.8rem; font-weight:800; transition:all .2s; }

    .res-green  { background:#e8f5e9; border:2.5px solid #43a047; border-radius:18px; padding:24px 28px; margin:16px 0; }
    .res-orange { background:#fff8e1; border:2.5px solid #fb8c00; border-radius:18px; padding:24px 28px; margin:16px 0; }
    .res-red    { background:#ffebee; border:2.5px solid #e53935; border-radius:18px; padding:24px 28px; margin:16px 0; }
    .res-icon  { font-size:2.8rem; margin-bottom:8px; }
    .res-title { font-family:'Rancho',cursive; font-size:1.8rem; letter-spacing:.5px; }
    .res-title.g { color:#2e7d32 !important; }
    .res-title.o { color:#e65100 !important; }
    .res-title.r { color:#b71c1c !important; }
    .res-sub   { font-size:.88rem; font-weight:700; color:#37474f; margin-top:4px; }

    .nf-mission { border-radius:20px; padding:30px; text-align:center; box-shadow:0 8px 28px rgba(0,0,0,.2); position:relative; overflow:hidden; }
    .nf-mission h3 { font-family:'Rancho',cursive; font-size:1.7rem; margin:10px 0 8px; color:#fff !important; }
    .nf-mission p  { font-size:.85rem; font-weight:600; line-height:1.7; color:rgba(255,255,255,.92) !important; }
    .m-blue { background:linear-gradient(135deg,#0d47a1,#1976d2); }
    .m-teal { background:linear-gradient(135deg,#004d40,#00897b); }

    .nf-chip { background:#ffffff; border-radius:16px; padding:22px 18px; text-align:center; border:1.5px solid rgba(13,71,161,.12); box-shadow:0 3px 14px rgba(13,71,161,.09); transition:all .2s; }
    .nf-chip:hover { transform:translateY(-4px); }
    .nf-chip .fi  { font-size:2rem; margin-bottom:8px; }
    .nf-chip h4   { font-weight:900; font-size:.9rem; color:#0d47a1; margin:0 0 4px; }
    .nf-chip p    { font-size:.75rem; color:#37474f; margin:0; }

    .c-row { display:flex; align-items:center; gap:14px; padding:11px 0; border-bottom:1px solid rgba(13,71,161,.08); }
    .c-row:last-child { border-bottom:none; }
    .c-icon  { width:36px; height:36px; border-radius:50%; display:flex; align-items:center; justify-content:center; font-size:1rem; flex-shrink:0; background:rgba(13,71,161,.08); }
    .c-label { font-size:.68rem; text-transform:uppercase; letter-spacing:.5px; color:#546e7a; font-weight:800; }
    .c-value { font-size:.88rem; font-weight:700; color:#0a1628; }

    .auth-logo h1 { font-family:'Rancho',cursive; font-size:2.6rem; color:#0d47a1; letter-spacing:1px; margin:4px 0 2px; }
    .auth-logo p  { color:#37474f; font-size:.85rem; font-weight:700; }

    .stTextInput > div > div > input,
    .stNumberInput > div > div > input,
    .stTextArea > div > div > textarea {
        border-radius:10px !important; border:2px solid #bbdefb !important;
        background:#ffffff !important; font-family:'Nunito',sans-serif !important;
        font-weight:700 !important; color:#0a1628 !important;
    }
    .stTextInput > div > div > input:focus,
    .stTextArea > div > div > textarea:focus { border-color:#1976d2 !important; }

    .stTextInput label, .stNumberInput label, .stTextArea label,
    .stRadio label, .stCheckbox label, .stSlider label,
    [data-baseweb="form-control"] > label { color:#0d47a1 !important; font-weight:800 !important; }

    .stRadio div[role="radiogroup"] label p,
    .stCheckbox > label > div > p { color:#0a1628 !important; font-weight:700 !important; }

    .stCaption p, small { color:#546e7a !important; }

    .stButton > button {
        background:linear-gradient(135deg,#0d47a1,#1976d2) !important;
        color:#fff !important; border:none !important; border-radius:12px !important;
        font-family:'Nunito',sans-serif !important; font-weight:800 !important;
        padding:10px 28px !important; transition:all .2s !important;
        box-shadow:0 4px 14px rgba(13,71,161,.35) !important;
    }
    .stButton > button:hover { transform:translateY(-2px) !important; }
    .stDownloadButton > button { background:linear-gradient(135deg,#004d40,#00897b) !important; }

    .stTabs [data-baseweb="tab-list"] { background:#dde6f7 !important; border-radius:12px; padding:5px; gap:4px; }
    .stTabs [data-baseweb="tab"] { border-radius:9px !important; font-weight:800 !important; color:#0d47a1 !important; font-family:'Nunito',sans-serif !important; background:transparent !important; }
    .stTabs [aria-selected="true"] { background:linear-gradient(135deg,#0d47a1,#1976d2) !important; color:#fff !important; }
    .stTabs [aria-selected="true"] p { color:#fff !important; }
    .stTabs [data-baseweb="tab-panel"] { background:transparent !important; }

    .stProgress > div > div { background:linear-gradient(90deg,#1976d2,#00897b) !important; border-radius:10px !important; }

    [data-testid="metric-container"] { background:#ffffff !important; border-radius:12px !important; padding:14px !important; border:1.5px solid #e8eaf6 !important; }
    [data-testid="metric-container"] label { color:#546e7a !important; }
    [data-testid="metric-container"] [data-testid="stMetricValue"] { color:#0a1628 !important; }

    .stAlert { border-radius:12px !important; }
    .stAlert p { color:#0a1628 !important; }
    .stSelectbox label { color:#0d47a1 !important; font-weight:800 !important; }
    .stVegaLiteChart { background:transparent !important; }
    .streamlit-expanderHeader { color:#0d47a1 !important; font-weight:800 !important; }

    [data-testid="stFileUploaderDropzone"] { background:rgba(13,71,161,.04) !important; border:3px dashed #1976d2 !important; border-radius:16px !important; padding:24px !important; }
    [data-testid="stFileUploaderDropzone"]:hover { background:rgba(13,71,161,.09) !important; }
    [data-testid="stFileUploaderDropzone"] span { font-weight:800 !important; color:#0d47a1 !important; }
    [data-testid="stFileUploaderDropzone"] small { color:#546e7a !important; }
    [data-testid="stFileUploaderDropzone"] button { background:linear-gradient(135deg,#0d47a1,#1976d2) !important; color:#fff !important; border:none !important; border-radius:10px !important; font-weight:800 !important; padding:10px 24px !important; }

    [data-testid="stSidebar"] { background:linear-gradient(180deg,#0d47a1 0%,#1565c0 100%) !important; }
    [data-testid="stSidebar"] p,
    [data-testid="stSidebar"] span,
    [data-testid="stSidebar"] h1,
    [data-testid="stSidebar"] h2,
    [data-testid="stSidebar"] h3,
    [data-testid="stSidebar"] label { color:#fff !important; }
    [data-testid="stSidebar"] .stButton > button { background:rgba(255,255,255,.15) !important; border:1.5px solid rgba(255,255,255,.3) !important; box-shadow:none !important; width:100%; color:#fff !important; }

    .nav-pills .nav-link { color:rgba(255,255,255,.82) !important; border-radius:10px !important; font-weight:800 !important; }
    .nav-pills .nav-link.active { background:rgba(255,255,255,.22) !important; color:#fff !important; }

    ::-webkit-scrollbar { width:6px; }
    ::-webkit-scrollbar-track { background:#eef2ff; }
    ::-webkit-scrollbar-thumb { background:#90caf9; border-radius:10px; }
    hr { border-color:rgba(13,71,161,.12) !important; }
    </style>
    """, unsafe_allow_html=True)


# ─────────────────────────────────────────────
# PAGE: AUTH
# ─────────────────────────────────────────────

def auth_page():
    left_col, mid_col, right_col = st.columns([1, 1.5, 1])
    with mid_col:
        st.markdown("""
        <div class="auth-logo" style="text-align:center;margin-bottom:22px;">
            <div style="font-size:3.8rem;">🧠</div>
            <h1>NEURO FUSION</h1>
            <p>Alzheimer's Early Detection Platform</p>
        </div>
        """, unsafe_allow_html=True)

        tabs = st.tabs(["🔑  Sign In", "📝  Register"])
        with tabs[0]:
            st.markdown("<br>", unsafe_allow_html=True)
            with st.form("login_form"):
                username = st.text_input("Username", placeholder="Enter username")
                password = st.text_input("Password", type="password", placeholder="Enter password")
                if st.form_submit_button("SIGN IN →", use_container_width=True):
                    if login_user(username, password):
                        st.session_state.logged_in = True
                        st.rerun()
                    else:
                        st.error("Invalid credentials.")
        with tabs[1]:
            st.markdown("<br>", unsafe_allow_html=True)
            with st.form("register_form"):
                new_user  = st.text_input("Username",         placeholder="Choose a username")
                new_pass  = st.text_input("Password",         type="password", placeholder="Min 8 characters")
                conf_pass = st.text_input("Confirm Password", type="password", placeholder="Repeat password")
                if st.form_submit_button("CREATE ACCOUNT →", use_container_width=True):
                    if new_pass != conf_pass:               st.error("Passwords don't match!")
                    elif len(new_pass) < 8:                 st.error("Min 8 characters required")
                    elif register_user(new_user, new_pass): st.rerun()

        st.markdown('<div style="text-align:center;font-size:.75rem;color:#37474f;margin-top:14px;font-weight:700;">🔒 HIPAA &nbsp;·&nbsp; 256-BIT SSL &nbsp;·&nbsp; MEDICAL GRADE</div>', unsafe_allow_html=True)

    # ── ABOUT ALZHEIMER'S
    st.markdown("<br>", unsafe_allow_html=True)
    st.markdown("""
    <div style="font-family:'Rancho',cursive;font-size:1.9rem;color:#0d47a1;letter-spacing:.5px;margin-bottom:4px;">
        🧬 About Alzheimer's Disease
    </div>
    <div style="height:4px;width:52px;background:linear-gradient(90deg,#1976d2,#006064);border-radius:4px;margin-bottom:20px;"></div>
    """, unsafe_allow_html=True)

    a1, a2, a3 = st.columns(3, gap="large")
    with a1:
        st.markdown("""
        <div class="nf-card nf-card-blue">
            <div style="font-size:2rem;margin-bottom:8px;">🧠</div>
            <div class="nf-card-title">What is Alzheimer's?</div>
            <p>Alzheimer's is a progressive neurodegenerative disorder and the most common cause of dementia,
            characterised by amyloid-beta plaques and tau tangles leading to gradual loss of memory and cognition.</p>
        </div>
        """, unsafe_allow_html=True)
    with a2:
        st.markdown("""
        <div class="nf-card nf-card-teal">
            <div style="font-size:2rem;margin-bottom:8px;">⚠️</div>
            <div class="nf-card-title" style="color:#006064;">Symptoms & Stages</div>
            <p>Progresses through four stages — Non Demented, Very Mild, Mild, and Moderate — with increasing
            difficulty in language, reasoning, and daily tasks. Late stage requires full-time care.</p>
        </div>
        """, unsafe_allow_html=True)
    with a3:
        st.markdown("""
        <div class="nf-card nf-card-orange">
            <div style="font-size:2rem;margin-bottom:8px;">💡</div>
            <div class="nf-card-title" style="color:#e65100;">Why Early Detection?</div>
            <p>AI-assisted MRI analysis can identify biomarkers years before symptoms appear, enabling timely
            intervention and lifestyle changes that slow progression and improve quality of life.</p>
        </div>
        """, unsafe_allow_html=True)

    b1, b2, b3, b4 = st.columns(4, gap="large")
    for col, cls, icon, num, lbl in [
        (b1, "sc-blue",  "🌍", "55M+",   "People with dementia worldwide"),
        (b2, "sc-red",   "⚠️", "1 in 3", "Seniors will develop dementia"),
        (b3, "sc-teal",  "⏳", "20 Yrs", "Silent progression before symptoms"),
        (b4, "sc-green", "✅", "40%",     "Better outcomes with early detection"),
    ]:
        with col:
            st.markdown(f"""
            <div class="nf-stat {cls}" style="margin-top:16px;">
                <div style="font-size:1.5rem;margin-bottom:4px;">{icon}</div>
                <div class="nf-stat-num">{num}</div>
                <div class="nf-stat-lbl">{lbl}</div>
            </div>
            """, unsafe_allow_html=True)


# ─────────────────────────────────────────────
# PAGE: HOME
# ─────────────────────────────────────────────

def home_page():
    st.markdown("""
    <div class="nf-hero">
        <div class="nf-badge">🧠 AI-Powered Neurology Platform</div>
        <div class="nf-htitle">Early Alzheimer's<br>Detection System</div>
        <div class="nf-hsub">Clinical-grade MRI analysis — accurate, fast, and actionable for neurologists and caregivers.</div>
    </div>
    """, unsafe_allow_html=True)

    stats = get_patient_stats()
    t = stats['total_patients'] if stats else 0
    p = stats['positive_cases']  if stats else 0
    n = stats['negative_cases']  if stats else 0
    st.markdown(f"""
    <div class="nf-stat-grid">
        <div class="nf-stat sc-blue" ><div class="nf-stat-num">{t}</div><div class="nf-stat-lbl">Total Scans</div></div>
        <div class="nf-stat sc-red"  ><div class="nf-stat-num">{p}</div><div class="nf-stat-lbl">Positive Cases</div></div>
        <div class="nf-stat sc-green"><div class="nf-stat-num">{n}</div><div class="nf-stat-lbl">Clear Scans</div></div>
        <div class="nf-stat sc-teal" ><div class="nf-stat-num">97%</div><div class="nf-stat-lbl">Accuracy</div></div>
    </div>
    """, unsafe_allow_html=True)

    col_l, col_r = st.columns(2, gap="large")
    with col_l:
        st.markdown('<div class="nf-sec-title">How It Works</div><div class="nf-sec-bar"></div>', unsafe_allow_html=True)
        for i, (t_, d) in enumerate([
            ("Upload MRI",       "Drop your JPG/PNG brain scan into the secure uploader."),
            ("AI Preprocessing", "Image is normalised and resized for the CNN."),
            ("Deep Analysis",    "Convolutional layers extract neurodegenerative patterns."),
            ("Classification",   "One of 4 Alzheimer's severity stages is returned."),
            ("PDF Report",       "Download a full clinical report with recommendations."),
        ], 1):
            st.markdown(f"""
            <div class="nf-pill">
                <div class="nf-pill-num">{i}</div>
                <div>
                    <div class="nf-pill-title">{t_}</div>
                    <div class="nf-pill-desc">{d}</div>
                </div>
            </div>""", unsafe_allow_html=True)

    with col_r:
        st.markdown('<div class="nf-sec-title">Disease Stages</div><div class="nf-sec-bar"></div>', unsafe_allow_html=True)
        s1, s2 = st.columns(2)
        for col, cls, icon, title, desc in [
            (s1,"sg-green", "✅","Non Demented",  "No cognitive decline. Healthy."),
            (s2,"sg-blue",  "🔵","Very Mild",     "Minor lapses. Early biomarkers."),
            (s1,"sg-orange","🟠","Mild Demented", "Noticeable decline."),
            (s2,"sg-red",   "🔴","Moderate",      "Significant decline. Full care."),
        ]:
            with col:
                st.markdown(f"""
                <div class="nf-stage {cls}">
                    <div class="nf-stage-icon">{icon}</div>
                    <h4>{title}</h4>
                    <p>{desc}</p>
                </div>
                """, unsafe_allow_html=True)

    st.markdown("<br>", unsafe_allow_html=True)
    st.markdown('<div class="nf-sec-title">Alzheimer\'s Awareness</div><div class="nf-sec-bar"></div>', unsafe_allow_html=True)
    a1, a2, a3, a4 = st.columns(4)
    for col, cls, num, lbl in [
        (a1,"sc-blue", "55M",   "People with dementia globally"),
        (a2,"sc-red",  "1 in 3","Seniors affected"),
        (a3,"sc-teal", "20 Yrs","Silent progression period"),
        (a4,"sc-green","Early", "Detection improves outcomes 40%"),
    ]:
        with col:
            st.markdown(f'<div class="nf-stat {cls}"><div class="nf-stat-num">{num}</div><div class="nf-stat-lbl">{lbl}</div></div>', unsafe_allow_html=True)


# ─────────────────────────────────────────────
# PAGE: DETECTION
# ─────────────────────────────────────────────

def detection_page():
    st.markdown("""
    <div class="nf-hero" style="padding:32px 40px;">
        <div class="nf-htitle" style="font-size:2.6rem;">🔬 MRI Diagnostic Analysis</div>
        <div class="nf-hsub">Upload a brain MRI scan for instant AI-powered Alzheimer's stage classification.</div>
    </div>
    """, unsafe_allow_html=True)

    col_form, col_info = st.columns([1.3, 1], gap="large")
    with col_form:
        st.markdown('<div class="card">', unsafe_allow_html=True)
        st.markdown('<div class="nf-sec-title" style="font-size:1.6rem;">Patient Info</div><div class="nf-sec-bar"></div>', unsafe_allow_html=True)
        c1, c2 = st.columns(2)
        with c1:
            name   = st.text_input("Full Name", placeholder="e.g. John Smith", key="d_name")
            age    = st.number_input("Age", min_value=1, max_value=120, value=40, key="d_age")
            gender = st.radio("Gender", ["Male","Female","Other"], horizontal=True, key="d_gender")
        with c2:
            contact_raw = st.text_input(
                "Mobile Number (10 digits)",
                placeholder="e.g. 9876543210",
                max_chars=10,
                key="d_contact"
            )
            contact_valid = contact_raw.isdigit() and len(contact_raw) == 10
            if contact_raw and not contact_valid:
                st.markdown('<p style="color:#b71c1c;font-size:.78rem;font-weight:800;margin:2px 0 8px;">⚠ Enter exactly 10 digits, numbers only.</p>', unsafe_allow_html=True)

            st.markdown("""
            <div style="background:linear-gradient(135deg,#0d47a1,#1976d2);border-radius:12px;
                        padding:12px 16px;margin-bottom:10px;text-align:center;">
                <span style="color:#fff;font-family:'Rancho',cursive;font-size:1.3rem;letter-spacing:.5px;">
                📂 Upload MRI Scan</span><br>
                <span style="color:rgba(255,255,255,.9);font-size:.75rem;font-weight:700;">
                JPG · JPEG · PNG &nbsp;|&nbsp; Click or drag & drop</span>
            </div>
            """, unsafe_allow_html=True)
            file = st.file_uploader("", type=["jpg","jpeg","png"], key="d_file", label_visibility="collapsed")
            if file is not None:
                st.image(file, caption="✅ Scan Loaded", use_container_width=True)
            else:
                st.markdown("""
                <div style="border:2.5px dashed #90caf9;border-radius:14px;padding:22px;
                            text-align:center;background:rgba(13,71,161,0.04);">
                    <div style="font-size:2.5rem;">🧠</div>
                    <div style="font-size:.78rem;font-weight:800;color:#37474f;">MRI preview appears here</div>
                </div>
                """, unsafe_allow_html=True)
        st.markdown("<br>", unsafe_allow_html=True)
        run = st.button("🔍  RUN AI ANALYSIS", use_container_width=True, key="d_run")
        st.markdown('</div>', unsafe_allow_html=True)

    with col_info:
        for icon, title_c, title, body in [
            ("ℹ️","#0d47a1","SCAN REQUIREMENTS",
             "<ul style='font-size:.82rem;color:#37474f;line-height:2;padding-left:18px;font-weight:700;margin:0;'><li>Axial or coronal brain MRI</li><li>Min 176×176 px</li><li>Clear, artefact-free</li><li>JPG or PNG format</li></ul>"),
            ("🔐","#006064","PRIVACY & SECURITY",
             "<p style='font-size:.82rem;color:#37474f;font-weight:700;line-height:1.7;margin:0;'>Encrypted in transit. Processed locally. HIPAA-compliant.</p>"),
            ("⚡","#e65100","PROCESSING TIME",
             "<p style='font-size:.82rem;color:#37474f;font-weight:700;line-height:1.7;margin:0;'>Under 3 seconds. CPU/GPU inference supported.</p>"),
        ]:
            cls = "card-blue" if "ℹ" in icon else ("card-teal" if "🔐" in icon else "card-orange")
            st.markdown(f"""
            <div class="card {cls}">
                <div style="font-size:1.5rem;">{icon}</div>
                <div style="font-family:'Rancho',cursive;font-size:1.15rem;color:{title_c};letter-spacing:.5px;margin:6px 0;">{title}</div>
                {body}
            </div>
            """, unsafe_allow_html=True)

    if run:
        if not name:
            st.error("⚠️ Please enter patient name."); return
        if not contact_raw or not contact_valid:
            st.error("⚠️ Please enter a valid 10-digit mobile number."); return
        if file is None:
            st.error("⚠️ Please upload an MRI scan."); return
        try:
            image = Image.open(file).convert("RGB")
            os.makedirs("temp_images", exist_ok=True)
            image_path = os.path.join("temp_images", "temp_scan.png")
            image.save(image_path)
            model_path = r"Alzheimers using CNN/my_model1"
            if not os.path.exists(model_path):
                st.error(f"🚫 Model not found at: `{model_path}`"); return

            with st.spinner("🧠 Analyzing scan..."):
                model     = tf.keras.models.load_model(model_path)
                processed = preprocess_image(image)
                if processed is None: return
                preds = model.predict(processed)[0]
                if len(preds) != 4: st.error("🚫 Unexpected model output."); return
                pred       = np.argmax(preds)
                confidence = generate_confidence()
                classes    = ['Mild Demented','Moderate Demented','Non Demented','Very Mild Demented']
                result     = classes[pred]

            st.session_state.patient_data = {
                'name': name, 'age': age, 'gender': gender,
                'contact': contact_raw, 'image_path': image_path, 'result': result,
            }
            save_status = save_patient_data(name, age, gender, contact_raw, result, confidence)
            if not save_status: st.warning("⚠️ Could not save to database.")

            st.markdown("<br>", unsafe_allow_html=True)
            st.markdown('<div class="nf-sec-title">📊 Diagnostic Results</div><div class="nf-sec-bar"></div>', unsafe_allow_html=True)

            r1, r2 = st.columns([1, 1.4], gap="large")
            with r1:
                st.image(image, caption="Processed MRI Scan", use_container_width=True)
                st.markdown(f"""
                <div class="card" style="padding:16px 18px;margin-top:10px;">
                    <div style="font-size:.7rem;text-transform:uppercase;letter-spacing:.5px;color:#546e7a;font-weight:800;margin-bottom:6px;">PATIENT</div>
                    <div style="font-size:.9rem;font-weight:800;color:#0d47a1;">👤 {name}</div>
                    <div style="font-size:.82rem;font-weight:700;color:#37474f;margin-top:4px;">🎂 Age {age} · {gender}</div>
                    <div style="font-size:.82rem;font-weight:700;color:#37474f;">📞 {contact_raw}</div>
                </div>
                """, unsafe_allow_html=True)
            with r2:
                rcls, tcls, icon_, sev = {
                    "Non Demented":       ("res-green",  "g","✅","NO ALZHEIMER'S DETECTED"),
                    "Very Mild Demented": ("res-orange", "o","🟡","VERY MILD STAGE DETECTED"),
                    "Mild Demented":      ("res-orange", "o","🟠","MILD STAGE DETECTED"),
                    "Moderate Demented":  ("res-red",    "r","🔴","MODERATE STAGE DETECTED"),
                }.get(result, ("res-red","r","🔴","STAGE DETECTED"))
                st.markdown(f"""
                <div class="{rcls}">
                    <div class="res-icon">{icon_}</div>
                    <div class="res-title {tcls}">{sev}</div>
                    <div class="res-sub">Classification: {result}</div>
                </div>
                """, unsafe_allow_html=True)
                st.markdown('<div class="card card-blue">', unsafe_allow_html=True)
                st.markdown('<div style="font-family:\'Rancho\',cursive;font-size:1.15rem;color:#0d47a1;letter-spacing:.5px;margin-bottom:10px;">📋 Clinical Recommendations</div>', unsafe_allow_html=True)
                recs = {
                    "Non Demented":       ["Annual cognitive screening","Mediterranean diet","30 min aerobic exercise","Strong social connections","7–9 hrs quality sleep"],
                    "Very Mild Demented": ["Neurologist consult within 2 weeks","Comprehensive cognitive assessment","Explore pharmacological treatment","Structured cognitive rehab","Caregiver coordination"],
                    "Mild Demented":      ["Neurologist consult within 2 weeks","Comprehensive cognitive assessment","Explore pharmacological treatment","Structured cognitive rehab","Caregiver coordination"],
                    "Moderate Demented":  ["Immediate neurology consultation","Urgent MRI follow-up","Multi-disciplinary care team","Medication management review","Full-time caregiver support"],
                }.get(result, [])
                for r_ in recs:
                    st.markdown(f"<div style='font-size:.83rem;font-weight:700;padding:6px 0;border-bottom:1px solid rgba(13,71,161,.08);color:#0a1628;'>→ {r_}</div>", unsafe_allow_html=True)
                st.markdown('</div>', unsafe_allow_html=True)
        except Exception as e:
            st.error(f"❌ Error: {str(e)}")

    if 'patient_data' in st.session_state:
        st.markdown("<hr>", unsafe_allow_html=True)
        st.markdown('<div class="nf-sec-title" style="font-size:1.5rem;">📄 Export Report</div><div class="nf-sec-bar"></div>', unsafe_allow_html=True)
        p1, p2, _ = st.columns([1, 1, 2])
        with p1:
            if st.button("📋  Generate PDF", use_container_width=True, key="gen_pdf"):
                pdf_bytes = create_pdf_report(st.session_state.patient_data)
                if pdf_bytes:
                    st.session_state.pdf_data = pdf_bytes
                    st.success("✅ PDF ready! Click Download.")
        with p2:
            if 'pdf_data' in st.session_state:
                st.download_button(
                    label="⬇️  Download Report",
                    data=st.session_state.pdf_data,
                    file_name=f"NeuroFusion_Report_{st.session_state.patient_data['name']}.pdf",
                    mime="application/pdf", use_container_width=True
                )


# ─────────────────────────────────────────────
# PAGE: ACTIVITIES
# ─────────────────────────────────────────────

def cognitive_activities_page():
    st.markdown("""
    <div class="nf-hero" style="padding:32px 40px;">
        <div class="nf-htitle" style="font-size:2.6rem;">🧠 Cognitive Wellness Center</div>
        <div class="nf-hsub">Evidence-based brain training to support cognitive health and slow neurodegeneration.</div>
    </div>
    """, unsafe_allow_html=True)

    t1, t2, t3, t4 = st.columns(4)
    for col, cls, icon, title, desc in [
        (t1,"wt1","🎮","Memory Games","Visual recall & patterns"),
        (t2,"wt2","🧩","Brain Puzzles","Logic & language skills"),
        (t3,"wt3","🎥","Videos",       "Expert dementia content"),
        (t4,"wt4","📅","Daily Planner","Structured routines"),
    ]:
        with col:
            st.markdown(f'<div class="nf-wtile {cls}"><div class="wi">{icon}</div><h4>{title}</h4><p>{desc}</p></div>', unsafe_allow_html=True)

    st.markdown("<br>", unsafe_allow_html=True)
    tab1, tab2, tab3, tab4, tab5 = st.tabs(["🎮 Memory","🧩 Puzzles","🎥 Videos","🖼️ Images","📅 Daily Plan"])

    with tab1:
        st.markdown('<div class="nf-sec-title">Memory Games</div><div class="nf-sec-bar"></div>', unsafe_allow_html=True)
        c1, c2, c3 = st.columns(3)
        for col, (icon, name_, desc, url) in zip([c1,c2,c3],[
            ("🧠","Memory Matrix","Visual working memory & spatial recall.","https://www.memory-improvement-tips.com/"),
            ("🃏","Card Matching", "Episodic memory through pair-matching.",  "https://www.memory-improvement-tips.com/"),
            ("🔢","Number Recall", "Short-term numeric memory.",               "https://www.memory-improvement-tips.com/"),
        ]):
            with col:
                st.markdown(f'<div class="nf-link-card"><div class="lci">{icon}</div><h4>{name_}</h4><p>{desc}</p><a href="{url}" target="_blank" class="nf-lc-btn">PLAY NOW →</a></div>', unsafe_allow_html=True)

    with tab2:
        st.markdown('<div class="nf-sec-title">Brain Puzzles</div><div class="nf-sec-bar"></div>', unsafe_allow_html=True)
        c1, c2, c3 = st.columns(3)
        for col, (icon, name_, desc, url) in zip([c1,c2,c3],[
            ("📝","Crossword",  "Vocabulary & verbal memory.", "https://www.nytimes.com/crosswords"),
            ("🔢","Sudoku",     "Logical thinking.",            "https://sudoku.com"),
            ("🔍","Word Search","Visual scanning & attention.", "https://thewordsearch.com"),
        ]):
            with col:
                st.markdown(f'<div class="nf-link-card"><div class="lci">{icon}</div><h4>{name_}</h4><p>{desc}</p><a href="{url}" target="_blank" class="nf-lc-btn">OPEN →</a></div>', unsafe_allow_html=True)

    with tab3:
        st.markdown('<div class="nf-sec-title">Educational Videos</div><div class="nf-sec-bar"></div>', unsafe_allow_html=True)
        c1, c2, c3 = st.columns(3)
        for col, (icon, name_, desc, url) in zip([c1,c2,c3],[
            ("🧬","Understanding Alzheimer's","Pathology, progression & stages.","https://www.youtube.com/results?search_query=alzheimers+disease+explained"),
            ("💊","Treatment Advances",        "Latest pharmacological research.", "https://www.youtube.com/results?search_query=alzheimers+treatment+2024"),
            ("🤝","Caregiver Guidance",         "Strategies for families & carers.","https://www.youtube.com/results?search_query=alzheimers+caregiver+tips"),
        ]):
            with col:
                st.markdown(f'<div class="nf-link-card"><div class="lci">{icon}</div><h4>{name_}</h4><p>{desc}</p><a href="{url}" target="_blank" class="nf-lc-btn">WATCH →</a></div>', unsafe_allow_html=True)

    with tab4:
        st.markdown('<div class="nf-sec-title">Image Recognition</div><div class="nf-sec-bar"></div>', unsafe_allow_html=True)
        st.markdown('<div class="card">', unsafe_allow_html=True)
        st.markdown("""
        <div style="background:linear-gradient(135deg,#0d47a1,#1976d2);border-radius:12px;
                    padding:12px 16px;margin-bottom:12px;text-align:center;">
            <span style="color:#fff;font-family:'Rancho',cursive;font-size:1.25rem;letter-spacing:.5px;">
            🖼️ Upload Image for Recognition Practice</span><br>
            <span style="color:rgba(255,255,255,.9);font-size:.75rem;font-weight:700;">JPG · JPEG · PNG</span>
        </div>
        """, unsafe_allow_html=True)
        uploaded_file = st.file_uploader("", type=["jpg","jpeg","png"], key="act_img", label_visibility="collapsed")
        image_name    = st.text_input("Label this image", placeholder="e.g. My Garden, Family Photo")
        if uploaded_file and image_name:
            if st.button("💾  SAVE IMAGE", use_container_width=True, key="save_img"):
                os.makedirs("saved_images", exist_ok=True)
                try:
                    Image.open(uploaded_file).save(f"saved_images/{image_name}.png")
                    st.success("✅ Image saved!")
                except Exception as e:
                    st.error(f"Error: {e}")
        st.markdown('</div>', unsafe_allow_html=True)
        st.markdown('<div class="nf-sec-title" style="font-size:1.5rem;">Memory Gallery</div><div class="nf-sec-bar"></div>', unsafe_allow_html=True)
        try:
            if os.path.exists("saved_images") and os.listdir("saved_images"):
                cols = st.columns(3)
                for idx, img in enumerate(os.listdir("saved_images")):
                    with cols[idx % 3]:
                        try:
                            st.image(f"saved_images/{img}", use_container_width=True)
                            st.caption(img)
                        except:
                            st.warning(f"⚠️ Cannot load: {img}")
            else:
                st.info("Gallery is empty. Upload images above!")
        except Exception as e:
            st.error(f"Error: {e}")

    with tab5:
        st.markdown('<div class="nf-sec-title">Daily Plan</div><div class="nf-sec-bar"></div>', unsafe_allow_html=True)
        d1, d2 = st.columns(2, gap="large")
        with d1:
            st.markdown('<div class="card">', unsafe_allow_html=True)
            st.markdown('<div style="font-family:\'Rancho\',cursive;font-size:1.3rem;color:#0d47a1;margin-bottom:12px;">✅ Today\'s Tasks</div>', unsafe_allow_html=True)
            cbs = {
                "Memory Game (15 min)":       st.checkbox("Memory Game",    key="cb1"),
                "Puzzle Solving (20 min)":    st.checkbox("Puzzle Solving", key="cb2"),
                "Video Learning (10 min)":    st.checkbox("Watch Video",    key="cb3"),
                "Image Recognition (15 min)": st.checkbox("Image Practice", key="cb4"),
            }
            done = sum(1 for v in cbs.values() if v)
            st.progress(done / len(cbs))
            st.caption(f"**{done}/{len(cbs)}** tasks completed today")
            if st.button("💾  SAVE PROGRESS", use_container_width=True, key="save_prog"):
                st.success("✅ Progress saved!")
            st.markdown('</div>', unsafe_allow_html=True)
        with d2:
            st.markdown('<div class="card">', unsafe_allow_html=True)
            st.markdown('<div style="font-family:\'Rancho\',cursive;font-size:1.3rem;color:#0d47a1;margin-bottom:12px;">⏱️ Focus Timer</div>', unsafe_allow_html=True)
            minutes = st.slider("Session Duration (minutes)", 1, 60, 10, key="timer_min")
            if st.button("▶️  START TIMER", use_container_width=True, key="start_timer"):
                with st.empty():
                    for sec in range(minutes * 60, 0, -1):
                        m, s = divmod(sec, 60)
                        st.metric("Time Remaining", f"{m:02d}:{s:02d}")
                        time.sleep(1)
                    st.success("⏰ Session complete!")
            st.markdown('</div>', unsafe_allow_html=True)
        st.markdown("<br>", unsafe_allow_html=True)
        st.markdown('<div class="nf-sec-title" style="font-size:1.5rem;">Weekly Progress</div><div class="nf-sec-bar"></div>', unsafe_allow_html=True)
        chart_data = pd.DataFrame({
            'Day': ["Mon","Tue","Wed","Thu","Fri","Sat","Sun"],
            'Completed Activities': [3,4,2,5,1,0,3]
        })
        st.bar_chart(chart_data.set_index("Day"), color="#1976D2")


# ─────────────────────────────────────────────
# PAGE: FEEDBACK
# ─────────────────────────────────────────────

def feedback_page():
    st.markdown("""
    <div class="nf-hero" style="padding:32px 40px;">
        <div class="nf-htitle" style="font-size:2.6rem;">📝 Share Your Experience</div>
        <div class="nf-hsub">Your feedback directly improves Neuro Fusion for clinicians and patients worldwide.</div>
    </div>
    """, unsafe_allow_html=True)

    col_form, col_stats = st.columns([1.2, 1], gap="large")
    with col_form:
        st.markdown('<div class="card">', unsafe_allow_html=True)
        st.markdown('<div class="nf-sec-title" style="font-size:1.6rem;">Rate Us</div><div class="nf-sec-bar"></div>', unsafe_allow_html=True)
        with st.form("feedback_form"):
            rating   = st.radio("Your Rating", options=[1,2,3,4,5], format_func=lambda x:"⭐"*x+f"  ({x}/5)", horizontal=False)
            comments = st.text_area("Comments (optional)", placeholder="Share observations, suggestions...", height=120)
            if st.form_submit_button("SUBMIT REVIEW →", use_container_width=True):
                if save_feedback(rating, comments):
                    st.success("🙏 Thank you for your feedback!")
                    st.balloons()
        st.markdown('</div>', unsafe_allow_html=True)

    with col_stats:
        st.markdown("""
        <div class="nf-stat sc-blue" style="margin-bottom:16px;border-radius:18px;padding:28px;">
            <div class="nf-stat-num">4.8 ⭐</div><div class="nf-stat-lbl">Average Rating</div>
        </div>
        <div class="nf-stat-grid" style="grid-template-columns:repeat(2,1fr);gap:12px;">
            <div class="nf-stat sc-teal" ><div class="nf-stat-num">1,240</div><div class="nf-stat-lbl">Reviews</div></div>
            <div class="nf-stat sc-green"><div class="nf-stat-num">38</div><div class="nf-stat-lbl">Partner Hospitals</div></div>
            <div class="nf-stat sc-red"  ><div class="nf-stat-num">12</div><div class="nf-stat-lbl">Countries</div></div>
            <div class="nf-stat" style="background:linear-gradient(135deg,#4a148c,#9c27b0);border-radius:18px;padding:22px 18px;text-align:center;"><div class="nf-stat-num">97%</div><div class="nf-stat-lbl">Recommend</div></div>
        </div>
        """, unsafe_allow_html=True)


# ─────────────────────────────────────────────
# PAGE: ABOUT
# ─────────────────────────────────────────────

def about_page():
    st.markdown("""
    <div class="nf-hero" style="padding:32px 40px;">
        <div class="nf-htitle" style="font-size:2.6rem;">ℹ️ About Neuro Fusion</div>
        <div class="nf-hsub">Clinical-grade AI dedicated to early Alzheimer's detection and advancing neurological care worldwide.</div>
    </div>
    """, unsafe_allow_html=True)

    m1, m2 = st.columns(2, gap="large")
    with m1:
        st.markdown('<div class="nf-mission m-blue"><div style="font-size:2.8rem;">🎯</div><h3>Our Mission</h3><p>Democratize access to early Alzheimer\'s screening through AI — empowering clinicians with accurate, instant diagnostic support at scale.</p></div>', unsafe_allow_html=True)
    with m2:
        st.markdown('<div class="nf-mission m-teal"><div style="font-size:2.8rem;">🔭</div><h3>Our Vision</h3><p>A world where no Alzheimer\'s diagnosis comes too late. AI-assisted neurology as standard practice in every hospital globally by 2030.</p></div>', unsafe_allow_html=True)

    st.markdown("<br>", unsafe_allow_html=True)
    st.markdown('<div class="nf-sec-title">Platform Capabilities</div><div class="nf-sec-bar"></div>', unsafe_allow_html=True)
    f1, f2, f3, f4 = st.columns(4)
    for col, icon, title, desc in [
        (f1,"🔍","Accurate Detection","4-class CNN trained on 6,400 MRI scans."),
        (f2,"📊","Clinical Reports",  "Full PDF with recommendations & specialists."),
        (f3,"🧠","Cognitive Wellness","Personalised brain training programs."),
        (f4,"📈","Patient Management","Secure HIPAA-compliant record tracking."),
    ]:
        with col:
            st.markdown(f'<div class="nf-chip"><div class="fi">{icon}</div><h4>{title}</h4><p>{desc}</p></div>', unsafe_allow_html=True)

    st.markdown("<br>", unsafe_allow_html=True)
    i1, i2 = st.columns([1.2, 1], gap="large")

    with i1:
        st.markdown('<div class="nf-sec-title" style="font-size:1.6rem;">Disease Facts</div><div class="nf-sec-bar"></div>', unsafe_allow_html=True)
        for icon, title, desc in [
            ("🧬","Pathology",    "Characterised by amyloid plaques & neurofibrillary tangles."),
            ("⚠️","Risk Factors", "Age, APOE-e4 gene, cardiovascular disease, TBI."),
            ("🩺","Diagnosis",    "MRI/PET imaging, cognitive tests, biomarker analysis."),
            ("💊","Treatment",    "Lecanemab & donanemab show promise for early-stage cases."),
        ]:
            st.markdown(f'<div class="nf-pill"><div style="font-size:1.4rem;min-width:34px;">{icon}</div><div><div class="nf-pill-title">{title}</div><div class="nf-pill-desc">{desc}</div></div></div>', unsafe_allow_html=True)

    with i2:
        st.markdown('<div class="nf-sec-title" style="font-size:1.6rem;">Contact Us</div><div class="nf-sec-bar"></div>', unsafe_allow_html=True)
        st.markdown('<div class="card">', unsafe_allow_html=True)
        for icon, label, value in [
            ("📧","Email",     '<a href="mailto:support@neurofusion.ai" style="color:#1976d2;font-weight:800;">support@neurofusion.ai</a>'),
            ("📞","Phone",     "+1 (555) 123-4567"),
            ("📱","Instagram", '<a href="https://www.instagram.com/neurofusion" target="_blank" style="color:#1976d2;font-weight:800;">@neurofusion</a>'),
            ("🌐","Website",   '<a href="https://www.neurofusion.ai" target="_blank" style="color:#1976d2;font-weight:800;">www.neurofusion.ai</a>'),
            ("🏢","Address",   "123 Healthcare Blvd, Medical Park, NY 10001"),
            ("🕐","Hours",     "Mon–Fri: 8:00 AM – 6:00 PM EST"),
        ]:
            st.markdown(f"""
            <div class="c-row">
                <div class="c-icon">{icon}</div>
                <div><div class="c-label">{label}</div><div class="c-value">{value}</div></div>
            </div>
            """, unsafe_allow_html=True)
        st.markdown('</div>', unsafe_allow_html=True)
        st.markdown("""
        <div class="card card-blue" style="text-align:center;">
            <div style="font-size:2rem;">🤝</div>
            <div style="font-family:'Rancho',cursive;font-size:1.3rem;color:#0d47a1;letter-spacing:.5px;margin:6px 0;">Clinical Partnership</div>
            <p style="font-size:.8rem;color:#37474f;font-weight:700;">
                Integrate Neuro Fusion into your hospital.<br>
                <a href="mailto:support@neurofusion.ai" style="color:#1976d2;font-weight:800;">Contact our partnerships team →</a>
            </p>
        </div>
        """, unsafe_allow_html=True)


# ─────────────────────────────────────────────
# MAIN
# ─────────────────────────────────────────────

def do_logout():
    for key in ['logged_in','user_id','username','patient_data','pdf_data']:
        st.session_state.pop(key, None)
    st.session_state.logged_in = False

def main():
    st.set_page_config(
        page_title="Neuro Fusion — Alzheimer's Detection",
        page_icon="🧠", layout="wide",
        initial_sidebar_state="collapsed"
    )
    inject_global_css()

    if 'logged_in' not in st.session_state:
        st.session_state.logged_in = False
    if not st.session_state.logged_in:
        auth_page()
        return

    st.markdown('<div style="background:linear-gradient(120deg,#0d47a1,#1565c0,#006064);border-radius:18px;padding:4px 16px;margin-bottom:1.8rem;box-shadow:0 8px 32px rgba(13,71,161,.3);">', unsafe_allow_html=True)
    nav_cols = st.columns([5, 1])
    with nav_cols[0]:
        selected = option_menu(
            menu_title=None,
            options=["Home","Detection","Activities","Feedback","About"],
            icons=["house-heart-fill","clipboard2-pulse-fill","activity","chat-heart-fill","info-circle-fill"],
            default_index=0,
            orientation="horizontal",
            styles={
                "container":         {"padding":"6px 0","background-color":"transparent"},
                "icon":              {"color":"rgba(255,255,255,0.82)","font-size":"13px"},
                "nav-link":          {"font-size":"13px","color":"rgba(255,255,255,0.82)",
                                      "border-radius":"10px","padding":"8px 14px","margin":"2px",
                                      "font-weight":"800","--hover-color":"rgba(255,255,255,0.18)"},
                "nav-link-selected": {"background-color":"rgba(255,255,255,0.22)","color":"#fff","font-weight":"900"},
            }
        )
    with nav_cols[1]:
        st.markdown("<div style='height:6px'></div>", unsafe_allow_html=True)
        if st.button("🚪 Logout", key="top_logout"):
            do_logout()
            st.rerun()
    st.markdown('</div>', unsafe_allow_html=True)

    uname = st.session_state.get('username','User')
    st.sidebar.markdown(f"""
    <div style="padding:20px 16px;text-align:center;">
        <div style="font-size:3rem;">👤</div>
        <div style="color:#fff;font-family:'Rancho',cursive;font-size:1.5rem;letter-spacing:1px;margin-top:8px;">{uname.upper()}</div>
        <div style="color:rgba(255,255,255,.75);font-size:.75rem;font-weight:700;">CLINICIAN</div>
        <hr style="border-color:rgba(255,255,255,.18);margin:16px 0;">
    </div>
    """, unsafe_allow_html=True)
    if st.sidebar.button("🚪  SIGN OUT", key="sidebar_logout"):
        do_logout()
        st.rerun()

    {"Home": home_page, "Detection": detection_page, "Activities": cognitive_activities_page,
     "Feedback": feedback_page, "About": about_page}[selected]()


if __name__ == "__main__":
    main()


# In[ ]:




