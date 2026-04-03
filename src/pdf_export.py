"""PDF导出模块"""
from io import BytesIO
from typing import List, Dict, Optional
from datetime import datetime

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle,
    PageBreak, Image
)
from reportlab.graphics.shapes import Drawing, Rect, String
from reportlab.graphics.charts.barcharts import VerticalBarChart
from reportlab.graphics.charts.linecharts import HorizontalLineChart
from reportlab.graphics.widgets.markers import makeMarker

from .models import Alert


def _create_pdf_buffer() -> BytesIO:
    """创建PDF缓冲区"""
    buffer = BytesIO()
    return buffer


def _get_styles():
    """获取PDF样式"""
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(
        name='ChineseTitle',
        parent=styles['Heading1'],
        fontName='Helvetica',
        fontSize=16,
        leading=20,
        alignment=1,  # 居中
    ))
    styles.add(ParagraphStyle(
        name='ChineseBody',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=10,
        leading=14,
    ))
    styles.add(ParagraphStyle(
        name='ChineseSmall',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=8,
        leading=10,
    ))
    styles.add(ParagraphStyle(
        name='AlertWarning',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=10,
        leading=14,
        textColor=colors.orange,
    ))
    styles.add(ParagraphStyle(
        name='AlertCritical',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=10,
        leading=14,
        textColor=colors.red,
    ))
    styles.add(ParagraphStyle(
        name='AlertOverbudget',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=10,
        leading=14,
        textColor=colors.darkred,
    ))
    return styles


def generate_patient_pdf(patient_detail: Dict) -> bytes:
    """生成患者费用报告PDF

    Args:
        patient_detail: 患者费用详情字典，包含:
            - patient_id, patient_name, dept, admission_date
            - days_in_hospital, order_count, total_cost
            - drg_code, drg_name, drg_standard
            - consumption_ratio, category_costs, daily_costs
            - alert_level, drg_statistics, drg_percentile, vs_drg_avg

    Returns:
        PDF文件内容的bytes
    """
    buffer = _create_pdf_buffer()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=20*mm,
        rightMargin=20*mm,
        topMargin=20*mm,
        bottomMargin=20*mm,
    )

    styles = _get_styles()
    story = []

    # ========== 标题 ==========
    story.append(Paragraph("患者费用报告", styles['ChineseTitle']))
    story.append(Spacer(1, 10*mm))
    story.append(Paragraph(f"生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}", styles['ChineseSmall']))
    story.append(Spacer(1, 10*mm))

    # ========== 基本信息 ==========
    story.append(Paragraph("基本信息", styles['Heading2']))

    basic_info = [
        ["患者ID", patient_detail.get('patient_id', '')],
        ["患者姓名", patient_detail.get('patient_name', '')],
        ["科室", patient_detail.get('dept', '')],
        ["入院日期", patient_detail.get('admission_date', '')],
        ["住院天数", str(patient_detail.get('days_in_hospital', 0))],
        ["医嘱数量", str(patient_detail.get('order_count', 0))],
    ]

    basic_table = Table(basic_info, colWidths=[80*mm, 90*mm])
    basic_table.setStyle(TableStyle([
        ('FONTNAME', (0, 0), (-1, -1), 'Helvetica'),
        ('FONTSIZE', (0, 0), (-1, -1), 10),
        ('TEXTCOLOR', (0, 0), (0, -1), colors.grey),
        ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
    ]))
    story.append(basic_table)
    story.append(Spacer(1, 8*mm))

    # ========== 费用概览 ==========
    story.append(Paragraph("费用概览", styles['Heading2']))

    total_cost = patient_detail.get('total_cost', 0)
    drg_standard = patient_detail.get('drg_standard', 0)
    consumption_ratio = patient_detail.get('consumption_ratio', 0)
    alert_level = patient_detail.get('alert_level')
    remaining = drg_standard - total_cost
    excess = total_cost - drg_standard if total_cost > drg_standard else 0

    cost_overview = [
        ["当前总费用", f"¥{total_cost:,.2f}"],
        ["DRG支付标准", f"¥{drg_standard:,.2f}"],
        ["消耗比例", f"{consumption_ratio:.1%}"],
        ["剩余额度", f"¥{remaining:,.2f}"],
        ["预计超支", f"¥{excess:,.2f}"],
    ]

    if alert_level:
        level_text = {"warning": "⚠ 警告", "critical": "⚡ 严重", "overbudget": "🔴 超支"}.get(alert_level, alert_level)
        cost_overview.append(["预警级别", level_text])

    cost_table = Table(cost_overview, colWidths=[80*mm, 90*mm])
    cost_table.setStyle(TableStyle([
        ('FONTNAME', (0, 0), (-1, -1), 'Helvetica'),
        ('FONTSIZE', (0, 0), (-1, -1), 10),
        ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
        # 超支行标红
        ('BACKGROUND', (0, -1), (-1, -1), colors.lightyellow) if alert_level == 'overbudget' else ('BACKGROUND', (0, -1), (-1, -1), colors.white),
    ]))
    story.append(cost_table)
    story.append(Spacer(1, 8*mm))

    # ========== DRG信息 ==========
    if patient_detail.get('drg_code'):
        story.append(Paragraph("DRG信息", styles['Heading2']))
        drg_info = [
            ["DRG编码", patient_detail.get('drg_code', '')],
            ["DRG名称", patient_detail.get('drg_name', '')],
        ]

        drg_stats = patient_detail.get('drg_statistics')
        if drg_stats:
            drg_info.append(["同组患者数", str(drg_stats.get('patient_count', 0))])
            drg_info.append(["同组平均费用", f"¥{drg_stats.get('avg_cost', 0):,.2f}"])
            drg_info.append(["同组中位数费用", f"¥{drg_stats.get('median_cost', 0):,.2f}"])

        drg_table = Table(drg_info, colWidths=[80*mm, 90*mm])
        drg_table.setStyle(TableStyle([
            ('FONTNAME', (0, 0), (-1, -1), 'Helvetica'),
            ('FONTSIZE', (0, 0), (-1, -1), 10),
            ('TEXTCOLOR', (0, 0), (0, -1), colors.grey),
            ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
        ]))
        story.append(drg_table)
        story.append(Spacer(1, 8*mm))

    # ========== 费用分类 ==========
    category_costs = patient_detail.get('category_costs', {})
    if category_costs:
        story.append(Paragraph("费用分类明细", styles['Heading2']))

        cat_data = [["费用类别", "金额", "占比"]]
        total = sum(category_costs.values())
        for cat, cost in sorted(category_costs.items(), key=lambda x: x[1], reverse=True):
            pct = (cost / total * 100) if total > 0 else 0
            cat_data.append([cat, f"¥{cost:,.2f}", f"{pct:.1f}%"])

        cat_table = Table(cat_data, colWidths=[60*mm, 55*mm, 55*mm])
        cat_table.setStyle(TableStyle([
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTNAME', (0, 1), (-1, -1), 'Helvetica'),
            ('FONTSIZE', (0, 0), (-1, -1), 9),
            ('ALIGN', (1, 0), (-1, -1), 'RIGHT'),
            ('ALIGN', (0, 0), (0, -1), 'LEFT'),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 5),
            ('TOPPADDING', (0, 0), (-1, -1), 5),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.lightgrey),
            ('BACKGROUND', (0, 0), (-1, 0), colors.lightblue),
        ]))
        story.append(cat_table)
        story.append(Spacer(1, 8*mm))

    # ========== 每日费用趋势 ==========
    daily_costs = patient_detail.get('daily_costs', [])
    if daily_costs:
        story.append(Paragraph("每日费用趋势", styles['Heading2']))

        daily_data = [["日期", "日费用", "累计费用"]]
        cumulative = 0
        for day in daily_costs:
            cumulative += day.get('cost', 0)
            daily_data.append([
                day.get('date', ''),
                f"¥{day.get('cost', 0):,.2f}",
                f"¥{cumulative:,.2f}"
            ])

        daily_table = Table(daily_data, colWidths=[60*mm, 55*mm, 55*mm])
        daily_table.setStyle(TableStyle([
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTNAME', (0, 1), (-1, -1), 'Helvetica'),
            ('FONTSIZE', (0, 0), (-1, -1), 9),
            ('ALIGN', (1, 0), (-1, -1), 'RIGHT'),
            ('ALIGN', (0, 0), (0, -1), 'LEFT'),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 5),
            ('TOPPADDING', (0, 0), (-1, -1), 5),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.lightgrey),
            ('BACKGROUND', (0, 0), (-1, 0), colors.lightblue),
        ]))
        story.append(daily_table)
        story.append(Spacer(1, 8*mm))

    # ========== 页脚 ==========
    story.append(Spacer(1, 10*mm))
    story.append(Paragraph(
        "本报告由 DRG在途成本实时仪表盘 自动生成，仅供参考",
        styles['ChineseSmall']
    ))

    doc.build(story)
    pdf_content = buffer.getvalue()
    buffer.close()
    return pdf_content


def generate_dept_pdf(dept: str, dept_summary: Dict, alerts: List[Alert]) -> bytes:
    """生成科室汇总PDF

    Args:
        dept: 科室名称
        dept_summary: 科室汇总字典，包含:
            - dept, patient_count, total_cost, avg_cost
            - avg_consumption_ratio, overbudget_count, alert_count
            - patients: List[patient_summary]
        alerts: 该科室的预警列表

    Returns:
        PDF文件内容的bytes
    """
    buffer = _create_pdf_buffer()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=20*mm,
        rightMargin=20*mm,
        topMargin=20*mm,
        bottomMargin=20*mm,
    )

    styles = _get_styles()
    story = []

    # ========== 标题 ==========
    story.append(Paragraph(f"科室汇总报告 - {dept}", styles['ChineseTitle']))
    story.append(Spacer(1, 5*mm))
    story.append(Paragraph(f"生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}", styles['ChineseSmall']))
    story.append(Spacer(1, 10*mm))

    # ========== 科室统计 ==========
    story.append(Paragraph("科室统计概览", styles['Heading2']))

    overview_data = [
        ["指标", "数值"],
        ["患者数量", str(dept_summary.get('patient_count', 0))],
        ["科室总费用", f"¥{dept_summary.get('total_cost', 0):,.2f}"],
        ["平均费用", f"¥{dept_summary.get('avg_cost', 0):,.2f}"],
        ["平均消耗比例", f"{dept_summary.get('avg_consumption_ratio', 0):.1%}"],
        ["超支患者数", str(dept_summary.get('overbudget_count', 0))],
        ["预警患者数", str(dept_summary.get('alert_count', 0))],
    ]

    overview_table = Table(overview_data, colWidths=[80*mm, 90*mm])
    overview_table.setStyle(TableStyle([
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTNAME', (0, 1), (-1, -1), 'Helvetica'),
        ('FONTSIZE', (0, 0), (-1, -1), 10),
        ('ALIGN', (1, 0), (1, -1), 'RIGHT'),
        ('ALIGN', (0, 0), (0, -1), 'LEFT'),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.lightgrey),
        ('BACKGROUND', (0, 0), (-1, 0), colors.lightblue),
    ]))
    story.append(overview_table)
    story.append(Spacer(1, 10*mm))

    # ========== 患者列表 ==========
    story.append(Paragraph("患者费用明细", styles['Heading2']))

    patients = dept_summary.get('patients', [])
    if patients:
        patient_data = [["患者ID", "姓名", "住院天数", "总费用", "DRG标准", "消耗比例", "状态"]]
        for p in patients:
            ratio = p.get('consumption_ratio', 0)
            alert_lvl = p.get('alert_level', '')
            if alert_lvl == 'overbudget':
                status = "超支"
            elif alert_lvl == 'critical':
                status = "严重"
            elif alert_lvl == 'warning':
                status = "警告"
            else:
                status = "正常"

            patient_data.append([
                p.get('patient_id', '')[:12],
                p.get('patient_name', ''),
                str(p.get('days_in_hospital', 0)),
                f"¥{p.get('total_cost', 0):,.0f}",
                f"¥{p.get('drg_standard', 0):,.0f}",
                f"{ratio:.1%}",
                status
            ])

        patient_table = Table(patient_data, colWidths=[28*mm, 22*mm, 18*mm, 25*mm, 25*mm, 22*mm, 18*mm])
        patient_table.setStyle(TableStyle([
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTNAME', (0, 1), (-1, -1), 'Helvetica'),
            ('FONTSIZE', (0, 0), (-1, -1), 8),
            ('ALIGN', (2, 0), (-1, -1), 'RIGHT'),
            ('ALIGN', (0, 0), (1, -1), 'LEFT'),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
            ('TOPPADDING', (0, 0), (-1, -1), 4),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.lightgrey),
            ('BACKGROUND', (0, 0), (-1, 0), colors.lightblue),
        ]))
        story.append(patient_table)
    else:
        story.append(Paragraph("暂无患者数据", styles['ChineseBody']))
    story.append(Spacer(1, 10*mm))

    # ========== 预警列表 ==========
    if alerts:
        story.append(Paragraph("预警患者列表", styles['Heading2']))

        alert_data = [["患者姓名", "预警级别", "当前费用", "DRG标准", "消耗比例", "预警信息"]]
        for a in alerts:
            if a.level == 'overbudget':
                level_str = "超支"
            elif a.level == 'critical':
                level_str = "严重"
            else:
                level_str = "警告"

            alert_data.append([
                a.patient_name,
                level_str,
                f"¥{a.cost:,.0f}",
                f"¥{a.standard:,.0f}",
                f"{a.ratio:.1%}",
                a.message[:30] + "..." if len(a.message) > 30 else a.message
            ])

        alert_table = Table(alert_data, colWidths=[25*mm, 18*mm, 25*mm, 25*mm, 22*mm, 55*mm])
        alert_table.setStyle(TableStyle([
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTNAME', (0, 1), (-1, -1), 'Helvetica'),
            ('FONTSIZE', (0, 0), (-1, -1), 8),
            ('ALIGN', (1, 0), (-1, -1), 'RIGHT'),
            ('ALIGN', (0, 0), (0, -1), 'LEFT'),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
            ('TOPPADDING', (0, 0), (-1, -1), 4),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.lightgrey),
            ('BACKGROUND', (0, 0), (-1, 0), colors.lightyellow),
        ]))
        story.append(alert_table)

    # ========== 页脚 ==========
    story.append(Spacer(1, 10*mm))
    story.append(Paragraph(
        "本报告由 DRG在途成本实时仪表盘 自动生成，仅供参考",
        styles['ChineseSmall']
    ))

    doc.build(story)
    pdf_content = buffer.getvalue()
    buffer.close()
    return pdf_content


def generate_alerts_pdf(alerts: List[Alert], filters: Optional[Dict] = None) -> bytes:
    """生成全院预警报告PDF

    Args:
        alerts: 全院预警列表
        filters: 过滤条件（可选），包含 level, dept

    Returns:
        PDF文件内容的bytes
    """
    buffer = _create_pdf_buffer()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=20*mm,
        rightMargin=20*mm,
        topMargin=20*mm,
        bottomMargin=20*mm,
    )

    styles = _get_styles()
    story = []

    # ========== 标题 ==========
    story.append(Paragraph("全院预警报告", styles['ChineseTitle']))
    story.append(Spacer(1, 5*mm))
    story.append(Paragraph(f"生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}", styles['ChineseSmall']))

    # 过滤条件
    if filters:
        filter_parts = []
        if filters.get('level'):
            filter_parts.append(f"级别: {filters['level']}")
        if filters.get('dept'):
            filter_parts.append(f"科室: {filters['dept']}")
        if filter_parts:
            story.append(Paragraph(f"过滤条件: {' | '.join(filter_parts)}", styles['ChineseSmall']))
    story.append(Spacer(1, 10*mm))

    # ========== 预警统计 ==========
    story.append(Paragraph("预警统计概览", styles['Heading2']))

    total = len(alerts)
    warning_count = sum(1 for a in alerts if a.level == 'warning')
    critical_count = sum(1 for a in alerts if a.level == 'critical')
    overbudget_count = sum(1 for a in alerts if a.level == 'overbudget')

    # 按科室统计
    from collections import defaultdict
    dept_counts = defaultdict(int)
    for a in alerts:
        dept_counts[a.dept] += 1

    stats_data = [
        ["指标", "数量"],
        ["预警患者总数", str(total)],
        ["警告级别", str(warning_count)],
        ["严重级别", str(critical_count)],
        ["超支级别", str(overbudget_count)],
        ["涉及科室数", str(len(dept_counts))],
    ]

    stats_table = Table(stats_data, colWidths=[80*mm, 90*mm])
    stats_table.setStyle(TableStyle([
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTNAME', (0, 1), (-1, -1), 'Helvetica'),
        ('FONTSIZE', (0, 0), (-1, -1), 10),
        ('ALIGN', (1, 0), (1, -1), 'RIGHT'),
        ('ALIGN', (0, 0), (0, -1), 'LEFT'),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.lightgrey),
        ('BACKGROUND', (0, 0), (-1, 0), colors.lightblue),
    ]))
    story.append(stats_table)
    story.append(Spacer(1, 10*mm))

    # ========== 科室分布 ==========
    if dept_counts:
        story.append(Paragraph("科室分布", styles['Heading2']))

        dept_data = [["科室", "预警患者数", "占比"]]
        for d, c in sorted(dept_counts.items(), key=lambda x: x[1], reverse=True):
            pct = (c / total * 100) if total > 0 else 0
            dept_data.append([d, str(c), f"{pct:.1f}%"])

        dept_table = Table(dept_data, colWidths=[80*mm, 60*mm, 50*mm])
        dept_table.setStyle(TableStyle([
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTNAME', (0, 1), (-1, -1), 'Helvetica'),
            ('FONTSIZE', (0, 0), (-1, -1), 10),
            ('ALIGN', (1, 0), (-1, -1), 'RIGHT'),
            ('ALIGN', (0, 0), (0, -1), 'LEFT'),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.lightgrey),
            ('BACKGROUND', (0, 0), (-1, 0), colors.lightblue),
        ]))
        story.append(dept_table)
        story.append(Spacer(1, 10*mm))

    # ========== 预警明细 ==========
    story.append(Paragraph("预警明细", styles['Heading2']))

    if alerts:
        # 按级别分组显示
        for level in ['overbudget', 'critical', 'warning']:
            level_alerts = [a for a in alerts if a.level == level]
            if not level_alerts:
                continue

            if level == 'overbudget':
                level_title = "🔴 超支预警"
            elif level == 'critical':
                level_title = "⚡ 严重预警"
            else:
                level_title = "⚠ 警告预警"

            story.append(Paragraph(level_title, styles['Heading3']))

            alert_data = [["患者姓名", "科室", "当前费用", "DRG标准", "消耗比例", "预警时间"]]
            for a in level_alerts:
                alert_data.append([
                    a.patient_name,
                    a.dept,
                    f"¥{a.cost:,.0f}",
                    f"¥{a.standard:,.0f}",
                    f"{a.ratio:.1%}",
                    a.timestamp
                ])

            alert_table = Table(alert_data, colWidths=[25*mm, 25*mm, 25*mm, 25*mm, 22*mm, 38*mm])
            alert_table.setStyle(TableStyle([
                ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                ('FONTNAME', (0, 1), (-1, -1), 'Helvetica'),
                ('FONTSIZE', (0, 0), (-1, -1), 8),
                ('ALIGN', (2, 0), (-1, -1), 'RIGHT'),
                ('ALIGN', (0, 0), (1, -1), 'LEFT'),
                ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
                ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
                ('TOPPADDING', (0, 0), (-1, -1), 4),
                ('GRID', (0, 0), (-1, -1), 0.5, colors.lightgrey),
                ('BACKGROUND', (0, 0), (-1, 0), colors.lightyellow if level != 'overbudget' else colors.pink),
            ]))
            story.append(alert_table)
            story.append(Spacer(1, 6*mm))
    else:
        story.append(Paragraph("暂无预警数据", styles['ChineseBody']))

    # ========== 页脚 ==========
    story.append(Spacer(1, 10*mm))
    story.append(Paragraph(
        "本报告由 DRG在途成本实时仪表盘 自动生成，仅供参考",
        styles['ChineseSmall']
    ))

    doc.build(story)
    pdf_content = buffer.getvalue()
    buffer.close()
    return pdf_content