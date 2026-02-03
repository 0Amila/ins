from flask import Flask, redirect, url_for, render_template, request, session, flash
from flask_session import Session
from otp import genotp
from cmail import send_mail
from stoken import endata, dndata
from werkzeug.utils import secure_filename
import bcrypt
import os
from mysql.connector import connection

# ---------------- DB CONNECTION ----------------
mydb = connection.MySQLConnection(
    user='root',
    host='localhost',
    password='210305',
    database='insurance_claim_system'
)

# ---------------- APP CONFIG ----------------
Base_DIR = os.path.abspath(os.path.dirname(__file__))
UPLOAD_FOLDER = os.path.join(Base_DIR, 'static', 'uploads', 'claims')
ALLOWED_EXTENSIONS = {'jpg', 'png', 'jpeg', 'pdf'}
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

app = Flask(__name__)
app.secret_key = 'Cookie@30'

app.config['SESSION_TYPE'] = 'filesystem'
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
Session(app)

# ---------------- HELPERS ----------------
def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

# ================= BASIC =================
@app.route('/')
def welcome():
    return render_template('welcome.html')

# ================= USER REGISTRATION =================
@app.route('/usersignup', methods=['GET', 'POST'])
def usersignup():
    if request.method == 'POST':
        name = request.form.get('name').strip()
        email = request.form.get('email').strip()
        password = request.form.get('password').strip()

        otp = genotp()
        userdata = {
            'name': name,
            'email': email,
            'password': password,
            'otp': otp
        }

        send_mail(
            to=email,
            subject='User OTP Verification',
            body=f'Your OTP is {otp}'
        )

        flash('OTP sent to your email')
        return redirect(url_for('userotp', data=endata(userdata)))

    return render_template('usersignup.html')

@app.route('/userotp/<data>', methods=['GET', 'POST'])
def userotp(data):
    try:
        user = dndata(data)
    except:
        flash('OTP verification failed')
        return redirect(url_for('usersignup'))

    if request.method == 'POST':
        if request.form.get('otp') == user['otp']:
            hashed = bcrypt.hashpw(
                user['password'].encode(),
                bcrypt.gensalt()
            )

            cursor = mydb.cursor(buffered=True)
            cursor.execute(
                "INSERT INTO users(name,email,password,is_verified) VALUES(%s,%s,%s,1)",
                [user['name'], user['email'], hashed]
            )
            mydb.commit()
            cursor.close()

            return redirect(url_for('userlogin'))

        flash('Wrong OTP')

    return render_template('userotp.html')

# ================= USER LOGIN =================
@app.route('/userlogin', methods=['GET', 'POST'])
def userlogin():
    if request.method == 'POST':
        email = request.form.get('email')
        password = request.form.get('password')

        if not email or not password:
            flash('All fields are required')
            return render_template('userlogin.html')

        email = email.strip()
        password = password.strip()

        cursor = mydb.cursor(buffered=True)
        cursor.execute(
            "SELECT user_id, password FROM users WHERE email=%s AND is_verified=1",
            [email]
        )
        user = cursor.fetchone()
        cursor.close()

        if user:
            stored_hash = user[1]
            if isinstance(stored_hash, str):
                stored_hash = stored_hash.encode()

            if bcrypt.checkpw(password.encode(), stored_hash):
                session['user'] = user[0]
                return redirect(url_for('userdashboard'))

        flash('Invalid email or password')
    return render_template('userlogin.html')


@app.route('/userdashboard')
def userdashboard():
    if session.get('user'):
        return render_template('userdashboard.html')
    flash('Login first')
    return redirect(url_for('userlogin'))

# ================= USER FORGOT PASSWORD =================
@app.route('/userforgot', methods=['GET', 'POST'])
def userforgot():
    if request.method == 'POST':
        email = request.form.get('email').strip()
        link = url_for('newpassword', data=endata(email), _external=True)

        send_mail(
            to=email,
            subject='Reset Password',
            body=f'Reset link: {link}'
        )
        flash('Reset link sent')

    return render_template('userforgot.html')

@app.route('/newpassword/<data>', methods=['GET', 'POST'])
def newpassword(data):
    email = dndata(data)

    if request.method == 'POST':
        newpass = bcrypt.hashpw(
            request.form.get('password').encode(),
            bcrypt.gensalt()
        )

        cursor = mydb.cursor(buffered=True)
        cursor.execute(
            "UPDATE users SET password=%s WHERE email=%s",
            [newpass, email]
        )
        mydb.commit()
        cursor.close()

        return redirect(url_for('userlogin'))

    return render_template('newpassword.html')

# ================= CLAIMS =================
@app.route('/file_claim', methods=['GET', 'POST'])
def file_claim():
    if not session.get('user'):
        return redirect(url_for('userlogin'))

    if request.method == 'POST':
        cursor = mydb.cursor(buffered=True)
        cursor.execute(
            """INSERT INTO claims
               (user_id, policy_number, claim_title, claim_description, claim_amount)
               VALUES(%s,%s,%s,%s,%s)""",
            [
                session['user'],
                request.form.get('policy'),
                request.form.get('title'),
                request.form.get('description'),
                request.form.get('amount')
            ]
        )
        mydb.commit()
        cursor.close()

        return redirect(url_for('my_claims'))

    return render_template('file_claim.html')

@app.route('/my_claims')
def my_claims():
    cursor = mydb.cursor(buffered=True)
    cursor.execute(
        "SELECT * FROM claims WHERE user_id=%s",
        [session.get('user')]
    )
    data = cursor.fetchall()
    cursor.close()

    return render_template('my_claims.html', claims=data)

@app.route('/upload_documents/<cid>', methods=['GET', 'POST'])
def upload_documents(cid):
    if request.method == 'POST':
        file = request.files['doc']
        if file and allowed_file(file.filename):
            fname = secure_filename(file.filename)
            path = os.path.join(app.config['UPLOAD_FOLDER'], fname)
            file.save(path)

            cursor = mydb.cursor(buffered=True)
            cursor.execute(
                "INSERT INTO claim_documents(claim_id,document_name,document_path) VALUES(%s,%s,%s)",
                [cid, fname, path]
            )
            mydb.commit()
            cursor.close()

            return redirect(url_for('claim_details', cid=cid))

    return render_template('upload_documents.html')

@app.route('/claim_details/<cid>')
def claim_details(cid):
    cursor = mydb.cursor(buffered=True)
    cursor.execute("SELECT * FROM claims WHERE claim_id=%s", [cid])
    data = cursor.fetchone()
    cursor.close()

    return render_template('claim_details.html', claim=data)

# ================= ADMIN =================
@app.route('/adminsignup', methods=['GET', 'POST'])
def adminsignup():
    if request.method == 'POST':
        otp = genotp()
        admindata = {
            'name': request.form.get('name'),
            'email': request.form.get('email'),
            'password': request.form.get('password'),
            'otp': otp
        }

        send_mail(
            to=admindata['email'],
            subject='Admin OTP',
            body=f'Your OTP is {otp}'
        )

        return redirect(url_for('adminotp', data=endata(admindata)))

    return render_template('adminsignup.html')

@app.route('/adminotp/<data>', methods=['GET', 'POST'])
def adminotp(data):
    admin = dndata(data)

    if request.method == 'POST':
        if request.form.get('otp') == admin['otp']:
            hashed = bcrypt.hashpw(admin['password'].encode(), bcrypt.gensalt())

            cursor = mydb.cursor(buffered=True)
            cursor.execute(
                "INSERT INTO admins(name,email,password) VALUES(%s,%s,%s)",
                [admin['name'], admin['email'], hashed]
            )
            mydb.commit()
            cursor.close()

            return redirect(url_for('adminlogin'))

        flash('Invalid OTP')

    return render_template('adminotp.html')

@app.route('/adminlogin', methods=['GET', 'POST'])
def adminlogin():
    if request.method == 'POST':
        email = request.form.get('email')
        password = request.form.get('password')

        if not email or not password:
            flash('All fields required')
            return render_template('adminlogin.html')

        cursor = mydb.cursor(buffered=True)
        cursor.execute(
            "SELECT admin_id, password FROM admins WHERE email=%s",
            [email.strip()]
        )
        admin = cursor.fetchone()
        cursor.close()

        if admin:
            stored_hash = admin[1]

            if isinstance(stored_hash, str):
                stored_hash = stored_hash.encode('utf-8')

            if bcrypt.checkpw(password.encode(), stored_hash):
                session['admin'] = admin[0]
                return redirect(url_for('adminpanel'))

        flash('Invalid admin credentials')
    return render_template('adminlogin.html')

@app.route('/adminforgot', methods=['GET', 'POST'])
def adminforgot():
    if request.method == 'POST':
        email = request.form.get('email')

        if not email:
            flash('Email is required')
            return render_template('adminforgot.html')

        cursor = mydb.cursor(buffered=True)
        cursor.execute(
            "SELECT COUNT(*) FROM admins WHERE email=%s",
            [email.strip()]
        )
        exists = cursor.fetchone()[0]
        cursor.close()

        if exists == 0:
            flash('Admin email not found')
            return render_template('adminforgot.html')

        link = url_for(
            'adminnewpassword',
            data=endata(email.strip()),
            _external=True
        )

        send_mail(
            to=email,
            subject='Admin Password Reset',
            body=f'Reset your password using this link:\n{link}'
        )

        flash('Password reset link sent to your email')
        return redirect(url_for('adminlogin'))

    return render_template('adminforgot.html')
@app.route('/adminnewpassword/<data>', methods=['GET', 'POST'])
def adminnewpassword(data):
    try:
        email = dndata(data)
    except:
        flash('Invalid or expired link')
        return redirect(url_for('adminlogin'))

    if request.method == 'POST':
        password = request.form.get('password')

        if not password:
            flash('Password required')
            return render_template('adminnewpassword.html')

        hashed = bcrypt.hashpw(
            password.encode(),
            bcrypt.gensalt()
        )

        cursor = mydb.cursor(buffered=True)
        cursor.execute(
            "UPDATE admins SET password=%s WHERE email=%s",
            [hashed, email]
        )
        mydb.commit()
        cursor.close()

        flash('Password updated successfully')
        return redirect(url_for('adminlogin'))

    return render_template('adminnewpassword.html')


@app.route('/adminpanel')
def adminpanel():
    if session.get('admin'):
        return render_template('adminpanel.html')
    return redirect(url_for('adminlogin'))

@app.route('/admin_claims')
def admin_claims():
    cursor = mydb.cursor(buffered=True)
    cursor.execute("SELECT * FROM claims")
    data = cursor.fetchall()
    cursor.close()

    return render_template('admin_claims.html', claims=data)
@app.route('/admin_reports')
def admin_reports():
    cursor = mydb.cursor(buffered=True)

    cursor.execute("SELECT COUNT(*) FROM claims")
    total = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM claims WHERE status='APPROVED'")
    approved = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM claims WHERE status='REJECTED'")
    rejected = cursor.fetchone()[0]

    cursor.close()

    return render_template(
        'admin_reports.html',
        total=total,
        approved=approved,
        rejected=rejected
    )

@app.route('/verify_claim/<cid>')
def verify_claim(cid):
    if not session.get('admin'):
        flash('Please login as admin')
        return redirect(url_for('adminlogin'))

    cursor = mydb.cursor(buffered=True)
    cursor.execute("SELECT * FROM claims WHERE claim_id=%s", [cid])
    claim = cursor.fetchone()
    cursor.close()

    if not claim:
        flash('Claim not found')
        return redirect(url_for('admin_claims'))

    return render_template('verify_claim.html', cid=cid, claim=claim)

@app.route('/approve_claim/<cid>')
def approve_claim(cid):
    cursor = mydb.cursor(buffered=True)
    cursor.execute(
        "UPDATE claims SET status='APPROVED' WHERE claim_id=%s",
        [cid]
    )
    mydb.commit()
    cursor.close()
    return redirect(url_for('adminpanel'))

@app.route('/reject_claim/<cid>')
def reject_claim(cid):
    cursor = mydb.cursor(buffered=True)
    cursor.execute(
        "UPDATE claims SET status='REJECTED' WHERE claim_id=%s",
        [cid]
    )
    mydb.commit()
    cursor.close()
    return redirect(url_for('adminpanel'))

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('welcome'))

if __name__ == '__main__':
    app.run(debug=True, use_reloader=True)

 