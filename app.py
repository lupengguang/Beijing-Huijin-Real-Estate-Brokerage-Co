from flask import Flask, render_template, request, jsonify, redirect, url_for
from flask_sqlalchemy import SQLAlchemy
from flask_cors import CORS

app = Flask(__name__)
# 放开所有跨域，前端本地提交不会报错
CORS(app)

# 数据库配置：文件存在app.py同目录
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///house.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
db = SQLAlchemy(app)


# ========== 数据库表：预约看房 ==========
class Book(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(50))
    phone = db.Column(db.String(20))
    house = db.Column(db.String(100))
    time = db.Column(db.String(50))
    remark = db.Column(db.String(200))


# ========== 数据库表：在线业务申请（咨询/委托/加盟/反馈） ==========
class Lead(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    biz_type = db.Column(db.String(30))      # 业务类型：购房咨询 / 房源委托 / 加盟合作 / 意见反馈
    name = db.Column(db.String(50))
    phone = db.Column(db.String(20))
    area = db.Column(db.String(80))          # 意向区域
    budget = db.Column(db.String(40))        # 预算区间
    content = db.Column(db.String(500))      # 需求说明
    created = db.Column(db.String(30))       # 提交时间


# ========== 1. 后台管理页面：查看 + 删除 ==========
@app.route('/admin')
def admin_page():
    all_books = Book.query.order_by(Book.id.desc()).all()
    all_leads = Lead.query.order_by(Lead.id.desc()).all()
    return render_template("admin.html", list=all_books, leads=all_leads)


# ========== 2. 接收预约看房表单 ==========
@app.route('/api/submit', methods=["POST"])
def submit():
    try:
        data = request.get_json(silent=True) or {}
        name = (data.get("name") or "").strip()
        phone = (data.get("phone") or "").strip()
        if not name or not phone:
            return jsonify({"code": 400, "msg": "姓名和手机号不能为空"}), 400

        new_book = Book(
            name=name,
            phone=phone,
            house=data.get("house", ""),
            time=data.get("time", ""),
            remark=data.get("remark", "")
        )
        db.session.add(new_book)
        db.session.commit()
        return jsonify({"code": 200, "msg": "预约提交成功！我们会尽快联系您"})
    except Exception:
        return jsonify({"code": 500, "msg": "提交失败，请稍后重试"}), 500


# ========== 3. 接收在线业务申请 ==========
@app.route('/api/lead', methods=["POST"])
def lead():
    try:
        data = request.get_json(silent=True) or {}
        name = (data.get("name") or "").strip()
        phone = (data.get("phone") or "").strip()
        if not name or not phone:
            return jsonify({"code": 400, "msg": "姓名和手机号不能为空"}), 400
        if not (phone.isdigit() and len(phone) == 11):
            return jsonify({"code": 400, "msg": "请输入 11 位手机号"}), 400

        from datetime import datetime
        new_lead = Lead(
            biz_type=data.get("type", "购房咨询"),
            name=name,
            phone=phone,
            area=data.get("area", ""),
            budget=data.get("budget", ""),
            content=data.get("content", ""),
            created=datetime.now().strftime("%Y-%m-%d %H:%M")
        )
        db.session.add(new_lead)
        db.session.commit()
        return jsonify({"code": 200, "msg": "提交成功！顾问会在 24 小时内联系您"})
    except Exception:
        return jsonify({"code": 500, "msg": "提交失败，请稍后重试"}), 500


# ========== 4. 删除预约记录 ==========
@app.route('/api/delete/<int:book_id>')
def delete_book(book_id):
    book = Book.query.get(book_id)
    if book:
        db.session.delete(book)
        db.session.commit()
    return redirect(url_for('admin_page'))


# ========== 5. 删除业务申请记录 ==========
@app.route('/api/lead/delete/<int:lead_id>')
def delete_lead(lead_id):
    item = Lead.query.get(lead_id)
    if item:
        db.session.delete(item)
        db.session.commit()
    return redirect(url_for('admin_page'))


# ========== 初始化数据库（第一次运行自动建表） ==========
with app.app_context():
    db.create_all()

if __name__ == '__main__':
    # 后台单独占用 5001，避免与整站接口 api_server.py 的 5000 端口冲突
    app.run(debug=True, host='0.0.0.0', port=5001)
