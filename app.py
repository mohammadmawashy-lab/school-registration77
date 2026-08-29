import os
import sqlite3
from flask import Flask, render_template, request, redirect, url_for, flash, send_from_directory
from werkzeug.utils import secure_filename
from reportlab.lib.pagesizes import A4
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Image as RLImage, Table, TableStyle
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib import colors
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

# مكتبات معالجة اللغة العربية
import arabic_reshaper
from bidi.algorithm import get_display

app = Flask(__name__)
app.secret_key = "school_secret_key_123"

UPLOAD_FOLDER = 'uploads'
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg'}
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['MAX_CONTENT_LENGTH'] = 50 * 1024 * 1024  # 50 ميجابايت

os.makedirs(UPLOAD_FOLDER, exist_ok=True)

# 1. تسجيل الخط العربي
FONT_PATH = 'alfont_com_AlFont_com_arialbd.ttf'
pdfmetrics.registerFont(TTFont('ArabicBold', FONT_PATH))

# دالة لتشكيل النص العربي وضبط اتجاهه من اليمين لليسار
def ar(text):
    if not text:
        return ""
    reshaped_text = arabic_reshaper.reshape(str(text))
    return get_display(reshaped_text)

@app.errorhandler(413)
def request_entity_too_large(error):
    flash('حجم المرفقات كبير جداً! الحد الأقصى المسموح به هو 50 ميجابايت.', 'danger')
    return redirect(url_for('register'))

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

# تهيئة جدول قاعدة البيانات المحدث بالبيانات الجديدة
def init_db():
    conn = sqlite3.connect('database.db')
    cursor = conn.cursor()
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS students_v3 (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_name TEXT NOT NULL,
            birth_date TEXT NOT NULL,
            gender TEXT NOT NULL,
            governorate TEXT NOT NULL,
            address TEXT NOT NULL,
            nearest_landmark TEXT NOT NULL,
            guardian_phone TEXT NOT NULL,
            backup_phone TEXT,
            notes TEXT,
            pdf_filename TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    conn.commit()
    conn.close()

init_db()

# دالة توليد ملف PDF مع دعم الخط العربي وحقول السكن الجديدة
def generate_student_pdf(data, files_map, output_path):
    doc = SimpleDocTemplate(
        output_path,
        pagesize=A4,
        rightMargin=30, leftMargin=30, topMargin=30, bottomMargin=30
    )
    story = []
    styles = getSampleStyleSheet()

    # أنماط النصوص بالخط العربي
    title_style = ParagraphStyle(
        'TitleStyle',
        parent=styles['Heading1'],
        fontName='ArabicBold',
        fontSize=18,
        alignment=1, # وسط
        textColor=colors.HexColor('#1e293b'),
        spaceAfter=15
    )
    
    sub_title_style = ParagraphStyle(
        'SubTitleStyle',
        parent=styles['Heading2'],
        fontName='ArabicBold',
        fontSize=13,
        alignment=2, # يمين
        textColor=colors.HexColor('#0f766e'),
        spaceBefore=10,
        spaceAfter=8
    )

    cell_style = ParagraphStyle(
        'CellStyle',
        parent=styles['Normal'],
        fontName='ArabicBold',
        fontSize=10,
        alignment=2, # يمين
        textColor=colors.HexColor('#334155')
    )

    # 1. عنوان الاستمارة
    story.append(Paragraph(ar("استمارة تسجيل التلميذ الإلكترونية لمدرسة جمال الدبان الابتدائية"), title_style))
    story.append(Spacer(1, 5))

    # 2. جدول البيانات الأساسية ومعلومات السكن
    info_data = [
        [
            Paragraph(f"<b>{ar('تاريخ الميلاد:')}</b> {data['birth_date']}", cell_style),
            Paragraph(f"<b>{ar('اسم الطالب:')}</b> {ar(data['student_name'])}", cell_style)
        ],
        [
            Paragraph(f"<b>{ar('الجنس:')}</b> {ar(data['gender'])}", cell_style),
            Paragraph(f"<b>{ar('المحافظة:')}</b> {ar(data['governorate'])}", cell_style)
        ],
        [
            Paragraph(f"<b>{ar('أقرب نقطة دالة:')}</b> {ar(data['nearest_landmark'])}", cell_style),
            Paragraph(f"<b>{ar('العنوان التفصيلي:')}</b> {ar(data['address'])}", cell_style)
        ],
        [
            Paragraph(f"<b>{ar('رقم الاحتياط:')}</b> {data['backup_phone'] or ar('لا يوجد')}", cell_style),
            Paragraph(f"<b>{ar('رقم ولي الأمر:')}</b> {data['guardian_phone']}", cell_style)
        ],
        [
            Paragraph(f"<b>{ar('الملاحظات:')}</b> {ar(data['notes']) or ar('لا يوجد')}", cell_style),
            Paragraph("", cell_style)
        ]
    ]

    t_info = Table(info_data, colWidths=[260, 260])
    t_info.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,-1), colors.HexColor('#f8fafc')),
        ('BOX', (0,0), (-1,-1), 1, colors.HexColor('#cbd5e1')),
        ('INNERGRID', (0,0), (-1,-1), 0.5, colors.HexColor('#e2e8f0')),
        ('TOPPADDING', (0,0), (-1,-1), 6),
        ('BOTTOMPADDING', (0,0), (-1,-1), 6),
    ]))
    
    # إضافة الصورة الشخصية إن وجدت
    if files_map.get('personal_photo'):
        try:
            img = RLImage(files_map['personal_photo'], width=80, height=100)
            table_with_photo = Table([
                [img, t_info]
            ], colWidths=[90, 430])
            table_with_photo.setStyle(TableStyle([('VALIGN', (0,0), (-1,-1), 'TOP')]))
            story.append(table_with_photo)
        except:
            story.append(t_info)
    else:
        story.append(t_info)

    story.append(Spacer(1, 10))

    # 3. المرفقات والمستمسكات (بعد إزالة بطاقة سكن الطالب)
    story.append(Paragraph(ar("المستمسكات المرفقة"), sub_title_style))
    
    doc_labels = [
        ('st_card_front', 'بطاقة الطالب (الوجه الأمامي)'),
        ('st_card_back', 'بطاقة الطالب (الوجه الخلفي)'),
        ('gr_card_front', 'بطاقة ولي الأمر (أمامي)'),
        ('gr_card_back', 'بطاقة ولي الأمر (خلفي)'),
        ('gr_housing_front', 'بطاقة سكن ولي الأمر (أمامي)'),
        ('gr_housing_back', 'بطاقة سكن ولي الأمر (خلفي)')
    ]

    images_cells = []
    for field_key, label in doc_labels:
        if files_map.get(field_key):
            try:
                img_path = files_map[field_key]
                img_widget = RLImage(img_path, width=230, height=135)
                images_cells.append([
                    Paragraph(f"<b>{ar(label)}</b>", cell_style),
                    img_widget
                ])
            except:
                pass

    grid_data = []
    for i in range(0, len(images_cells), 2):
        row = []
        cell1 = Table([[images_cells[i][0]], [images_cells[i][1]]], colWidths=[240])
        cell1.setStyle(TableStyle([('ALIGN', (0,0), (-1,-1), 'CENTER'), ('BOX', (0,0), (-1,-1), 0.5, colors.HexColor('#cbd5e1'))]))
        row.append(cell1)

        if i + 1 < len(images_cells):
            cell2 = Table([[images_cells[i+1][0]], [images_cells[i+1][1]]], colWidths=[240])
            cell2.setStyle(TableStyle([('ALIGN', (0,0), (-1,-1), 'CENTER'), ('BOX', (0,0), (-1,-1), 0.5, colors.HexColor('#cbd5e1'))]))
            row.append(cell2)
        else:
            row.append("")
        grid_data.append(row)

    if grid_data:
        grid_table = Table(grid_data, colWidths=[260, 260])
        grid_table.setStyle(TableStyle([
            ('VALIGN', (0,0), (-1,-1), 'TOP'),
            ('BOTTOMPADDING', (0,0), (-1,-1), 8)
        ]))
        story.append(grid_table)

    doc.build(story)

@app.route('/')
def index():
    return redirect(url_for('register'))

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        student_name = request.form.get('student_name')
        birth_date = request.form.get('birth_date')
        gender = request.form.get('gender')
        governorate = request.form.get('governorate')
        address = request.form.get('address')
        nearest_landmark = request.form.get('nearest_landmark')
        guardian_phone = request.form.get('guardian_phone')
        backup_phone = request.form.get('backup_phone')
        notes = request.form.get('notes')

        # إزالة st_housing_front من الحقول المرفوعة لعدم الحاجة إليها
        file_fields = [
            'personal_photo', 'st_card_front', 'st_card_back',
            'gr_card_front', 'gr_card_back', 'gr_housing_front', 'gr_housing_back'
        ]

        saved_files = {}
        for field in file_fields:
            file = request.files.get(field)
            if file and allowed_file(file.filename):
                fname = secure_filename(file.filename)
                unique_name = f"{guardian_phone}_{field}_{fname}"
                save_path = os.path.join(app.config['UPLOAD_FOLDER'], unique_name)
                file.save(save_path)
                saved_files[field] = save_path

        pdf_filename = f"STU_{guardian_phone}_{secure_filename(student_name)}.pdf"
        pdf_path = os.path.join(app.config['UPLOAD_FOLDER'], pdf_filename)

        data_dict = {
            'student_name': student_name,
            'birth_date': birth_date,
            'gender': gender,
            'governorate': governorate,
            'address': address,
            'nearest_landmark': nearest_landmark,
            'guardian_phone': guardian_phone,
            'backup_phone': backup_phone,
            'notes': notes
        }

        try:
            generate_student_pdf(data_dict, saved_files, pdf_path)
        except Exception as e:
            flash(f'حدث خطأ أثناء توليد ملف الـ PDF: {str(e)}', 'danger')
            return redirect(request.url)

        conn = sqlite3.connect('database.db')
        cursor = conn.cursor()
        cursor.execute('''
            INSERT INTO students_v3 (student_name, birth_date, gender, governorate, address, nearest_landmark, guardian_phone, backup_phone, notes, pdf_filename)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (student_name, birth_date, gender, governorate, address, nearest_landmark, guardian_phone, backup_phone, notes, pdf_filename))
        conn.commit()
        conn.close()

        flash('تم حفظ الاستمارة وتجميع الكراس المرفق بصيغة PDF بنجاح!', 'success')
        return redirect(url_for('register'))

    return render_template('register.html')

@app.route('/admin')
def admin():
    conn = sqlite3.connect('database.db')
    cursor = conn.cursor()
    cursor.execute('SELECT * FROM students_v3 ORDER BY id DESC')
    records = cursor.fetchall()
    conn.close()
    return render_template('admin.html', records=records)

@app.route('/uploads/<filename>')
def download_file(filename):
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename)

if __name__ == '__main__':
    app.run(debug=True)
