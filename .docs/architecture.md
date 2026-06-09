# Migration Data Pipeline Architecture

เอกสารฉบับนี้อธิบายโครงสร้างสถาปัตยกรรม แนวคิด และเทคโนโลยีที่ใช้ในระบบ Migration Data Pipeline สำหรับการย้ายข้อมูลจากระบบเดิมไปยังระบบใหม่บน Windows Server 2025

## 1. Overview
ระบบ Migration นี้ถูกออกแบบมาเพื่อทำหน้าที่เป็น ETL (Extract, Transform, Load) Pipeline แบบ Batch Processing โดยเน้นความเร็วในการย้ายข้อมูลขนาดใหญ่ (High-volume data) และความน่าเชื่อถือ (Reliability) ของข้อมูลผ่านการทำ Re-runnable scripts.

## 2. Technology Stack
*   **Operating System:** Windows Server 2025 Standard
*   **Programming Language:** Python 3.x
*   **Automation:** Windows Batch File (.bat)
*   **Databases:**
    *   **Source:** 
        *   PostgreSQL 9.4 (Legacy, Encoding Win874)
        *   Oracle Database (Cis3)
        *   MongoDB (Legacy Cluster)
    *   **Target:** 
        *   PostgreSQL 16 (Modern, Encoding UTF-8)
        *   MongoDB 8.1
*   **Key Libraries:**
    *   `psycopg2`: สำหรับเชื่อมต่อและจัดการ PostgreSQL ด้วยประสิทธิภาพสูง
    *   `pymongo`: สำหรับการจัดการข้อมูล NoSQL บน MongoDB
    *   `configparser`: สำหรับจัดการไฟล์ Configuration (.ini)

## 3. Architecture Concepts

### 3.1 Migration Strategy: Truncate-Insert Pattern
เพื่อให้ระบบสามารถรันซ้ำได้ (Idempotent) และจัดการกับข้อมูลที่อาจมีการเปลี่ยนแปลงใน Source ระบบจึงใช้แนวคิด:
1.  **Drop/Truncate Target:** ล้างข้อมูลเดิมในตารางเป้าหมาย
2.  **Batch Load:** ดึงข้อมูลจาก Source และ Insert เข้า Target แบบ Batch (ขนาด 5,000 - 10,000 แถวต่อครั้ง) เพื่อลด Overhead ของ Network และ Disk I/O
3.  **Post-Indexing:** สร้าง Index หลังจาก Load ข้อมูลเสร็จสิ้น เพื่อให้การ Insert ทำได้รวดเร็วที่สุด

### 3.2 Data Flow
1.  **Step 1 (Oracle Schema):** ย้ายข้อมูลโครงสร้างพื้นฐาน (Pipe, Meter, Valve, etc.) จาก PostgreSQL 9.4 ไปยัง PostgreSQL 16
2.  **Step 2 (DMA Boundary):** ย้ายข้อมูลขอบเขตพื้นที่จ่ายน้ำ
3.  **Step 3 (Customer Data):** ย้ายข้อมูลผู้ใช้น้ำ (bl_customer) แยกตาม Zone (r1-r10)
4.  **Step 4 (MongoDB Collections):** Clone ข้อมูล NoSQL จาก Production ไปยัง Server ใหม่

### 3.3 Design Patterns
*   **Centralized Configuration:** ตั้งค่าฐานข้อมูลและพารามิเตอร์การรันไว้ที่ `config/config.ini`
*   **Modular Scripts:** แยก Logic การ Migration ตามกลุ่มข้อมูลเพื่อให้ง่ายต่อการ Debug และ Maintenance
*   **Logging & Error Handling:** มีการเก็บ Log การทำงานและตรวจสอบ `ERRORLEVEL` ใน Batch file เพื่อหยุดการทำงานทันทีหากเกิดข้อผิดพลาดในขั้นตอนใดขั้นตอนหนึ่ง

## 4. Hardware Infrastructure (Environment)
*   **CPU:** Intel(R) Xeon(R) Gold 6226R @ 2.90GHz (8 Processors)
*   **RAM:** 16GB
*   **Network:** การเชื่อมต่อข้ามวง Network ระหว่าง 192.168.x.x (Source) และ 10.250.x.x (Target)
