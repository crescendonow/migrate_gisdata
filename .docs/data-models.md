# Data Models and Migration Flows

เอกสารนี้แสดงรายละเอียดของ Schema, Table, Collection และทิศทางการไหลของข้อมูล (Data Flow) ในระบบ Migration

## 1. Relational Data Models (PostgreSQL)

ระบบแบ่งข้อมูลออกเป็น 3 Schema หลักบนฐานข้อมูลเป้าหมาย (`gis_data`):

### 1.1 Schema: `oracle`
เก็บข้อมูลโครงสร้างพื้นฐานด้านประปาที่ถูกแปลงมาจากระบบ Oracle เดิม ข้อมูลจะถูกแยกตามเขตพื้นที่ (Region) r1 ถึง r10

| Table Pattern | Description | Key Columns |
| :--- | :--- | :--- |
| `r{r}_pipe` | ข้อมูลท่อประปา | `pipe_id`, `pwa_code`, `wkb_geometry` (Line) |
| `r{r}_meter` | ข้อมูลมาตรวัดน้ำ | `bldg_id`, `custcode`, `wkb_geometry` (Point) |
| `r{r}_valve` | ข้อมูลประตูน้ำ | `valve_id`, `pwa_code`, `wkb_geometry` (Point) |
| `r{r}_firehydrant` | ข้อมูลหัวรับน้ำดับเพลิง | `fire_id`, `pwa_code`, `wkb_geometry` (Point) |
| `r{r}_bldg` | ข้อมูลอาคาร/สิ่งปลูกสร้าง | `bldg_id`, `pwa_code`, `wkb_geometry` (Polygon) |
| `r{r}_buffer` | พื้นที่ Buffer สำหรับวิเคราะห์ | `pwa_code`, `geom` (Polygon) |

### 1.2 Schema: `pwa_dma`
เก็บข้อมูลขอบเขตพื้นที่บริหารจัดการน้ำสูญเสีย (District Meter Area)

| Table Name | Description | Key Columns |
| :--- | :--- | :--- |
| `dma_boundary` | ขอบเขต DMA ปัจจุบัน | `dma_no`, `pwa_code`, `wkb_geometry` |
| `dma_boundary_backup` | ข้อมูลสำรองขอบเขต DMA | `dma_no`, `date_backup` |

### 1.3 Schema: `giswebm_stamp`
เก็บข้อมูลรายละเอียดผู้ใช้น้ำที่ถูก Stamp ข้อมูลตามรอบการประมวลผล

| Table Pattern | Description | Key Columns |
| :--- | :--- | :--- |
| `r{r}_bl_customer` | รายละเอียดผู้ใช้น้ำรายเขต | `custcode`, `meterno`, `avgwtusg`, `wkb_geometry` |

---

## 2. NoSQL Data Models (MongoDB)

ข้อมูลใน MongoDB ถูกเก็บในฐานข้อมูล `vallaris_feature` โดยมีโครงสร้างหลักดังนี้:

### 2.1 Metadata Collection: `collections`
ใช้เก็บโครงสร้างและคำอธิบายของชั้นข้อมูล
*   `_id`: Object ID อ้างอิงไปยัง Feature Collection
*   `alias`: ชื่อเรียก เช่น `b5531023_meter` (รหัสสาขา_ชื่อชั้นข้อมูล)

### 2.2 Feature Collections: `features_{collection_id}`
เก็บข้อมูลเชิงพื้นที่และ Attribute ในรูปแบบ GeoJSON/BSON
*   `geometry`: ข้อมูลพิกัด (Point, LineString, Polygon)
*   `properties`: ข้อมูล Attribute ของ Feature นั้นๆ
*   **Indexing:** มีการทำ Spatial Index (`2dsphere`) และ Attribute Index ตามความเหมาะสม

---

## 3. Data Migration Flow

กระบวนการเคลื่อนย้ายข้อมูลถูกแบ่งออกเป็น 4 ระยะ:

```mermaid
graph TD
    subgraph "Source (Legacy Systems)"
        S_PG[PostgreSQL 9.4 Win874]
        S_MG[MongoDB Legacy Cluster]
    end

    subgraph "Migration Pipeline (Python Scripts)"
        P1[mg1.1: Oracle Schema Migration]
        P2[mg1.2: DMA Migration]
        P3[mg1.3: Customer Migration]
        P4[mg1.4: MongoDB Clone/Sync]
    end

    subgraph "Target (Modern Systems)"
        T_PG[PostgreSQL 16 UTF-8]
        T_MG[MongoDB 8.1]
    end

    S_PG --> P1 --> T_PG
    S_PG --> P2 --> T_PG
    S_PG --> P3 --> T_PG
    S_MG --> P4 --> T_MG
```

### รายละเอียด Flow:
1.  **Extraction:** Script ดึงข้อมูลแบบ Batch (5,000 docs/rows) เพื่อลดภาระของ Source Database
2.  **Transformation (Implicit):** 
    *   แปลง Encoding จาก Win874 เป็น UTF-8 (ผ่านการตั้งค่า connection client encoding)
    *   คงโครงสร้าง Schema เดิมแต่เพิ่มประสิทธิภาพด้วย Indexing แบบใหม่
3.  **Loading:** 
    *   ใช้ `TRUNCATE` เพื่อล้างข้อมูลเก่าก่อน Insert ใหม่ (Idempotent Load)
    *   สร้าง Index หลังจากข้อมูลเข้าครบทั้งหมดเพื่อความเร็วสูงสุด
