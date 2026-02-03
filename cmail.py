import smtplib
from email.message import EmailMessage
def send_mail(to,subject,body):
    server=smtplib.SMTP_SSL('smtp.gmail.com',465)
    server.login('amilaparveen21@gmail.com','xvmp ezbj jmoi cwtg')
    msg=EmailMessage()
    msg['FROM']='amilaparveen21@gmail.com'
    msg['TO']=to
    msg['SUBJECT']=subject
    msg.set_content(body)
    server.send_message(msg)
    server.close()