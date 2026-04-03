"""DRG在途成本仪表盘CLI模块"""
import csv
import os
import sys
from pathlib import Path
from typing import Optional, List

import click
import yaml
import json
import time
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.text import Text
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn, TaskProgressColumn
from rich.live import Live
from rich.layout import Layout
from rich import box

# 添加项目根目录到路径
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from src.drg_loader import DRGWeightLoader
from src.his_adapter import HISDataAdapter
from src.cost_engine import CostEngine
from src.alert_engine import AlertEngine

console = Console()


def load_config(config_path: str = "config.yaml") -> dict:
    """加载配置文件"""
    if os.path.exists(config_path):
        with open(config_path, "r", encoding="utf-8") as f:
            return yaml.safe_load(f)
    return {}


def init_components(config_path: str = "config.yaml"):
    """初始化所有组件

    Returns:
        (drg_loader, his_adapter, cost_engine, alert_engine)
    """
    config = load_config(config_path)

    # 初始化DRG权重表加载器
    drg_loader = DRGWeightLoader(config)

    # 加载DRG权重表
    drg_weight_path = config.get("drg_weight_table_path", "data/sample_drg_weights.csv")
    if os.path.exists(drg_weight_path):
        drg_loader.load_from_csv(drg_weight_path)
    else:
        console.print(f"[yellow]警告: DRG权重表文件不存在: {drg_weight_path}[/yellow]")

    # 加载点数单价
    point_price_path = config.get("point_price_path", "data/sample_point_price.csv")
    if os.path.exists(point_price_path):
        drg_loader.load_point_prices(point_price_path)
    else:
        # 设置默认点数单价
        drg_loader.set_default_point_price(100.0)

    # 初始化HIS数据适配器
    his_adapter = HISDataAdapter()

    # 加载HIS数据
    his_data_path = config.get("his_data_path", "data/sample_his_orders.csv")
    if os.path.exists(his_data_path):
        his_adapter.load_orders_from_csv(his_data_path)
    else:
        console.print(f"[yellow]警告: HIS数据文件不存在: {his_data_path}[/yellow]")

    # 初始化成本计算引擎
    cost_engine = CostEngine(drg_loader, his_adapter)

    # 初始化预警引擎
    alert_engine = AlertEngine(cost_engine, config_path)

    return drg_loader, his_adapter, cost_engine, alert_engine


@click.group()
@click.version_option(version="1.0.0")
def cli():
    """DRG在途成本实时仪表盘 - CLI工具

    用于查询患者费用、科室汇总和预警信息。
    """
    pass


@cli.command()
@click.option("--patient-id", "-p", required=True, help="患者ID")
@click.option("--config", "-c", default="config.yaml", help="配置文件路径")
@click.option("--detail", is_flag=True, help="显示费用分类明细（文本柱状图）")
@click.option("--alert", is_flag=True, help="仅显示有预警的患者（与其他过滤条件结合）")
@click.option("--export-csv", "-e", help="导出患者费用明细为CSV文件路径")
def patient(patient_id: str, config: str, detail: bool, alert: bool, export_csv: Optional[str]):
    """查询患者费用明细

    显示指定患者的费用明细、DRG标准、消耗比例和预警状态。
    支持 --detail 显示文本柱状图，--export-csv 导出CSV。
    """
    try:
        drg_loader, his_adapter, cost_engine, alert_engine = init_components(config)

        # 检查患者是否存在
        patient_ids = his_adapter.get_patient_ids()
        if patient_id not in patient_ids:
            console.print(f"[red]错误: 未找到患者ID: {patient_id}[/red]")
            console.print(f"可用患者ID: {', '.join(patient_ids[:10])}{'...' if len(patient_ids) > 10 else ''}")
            sys.exit(1)

        # 获取费用汇总
        summary = cost_engine.get_cost_summary(patient_id)
        if summary is None:
            console.print(f"[red]错误: 无法计算患者 {patient_id} 的费用[/red]")
            sys.exit(1)

        # 显示基本信息
        console.print(f"\n[bold cyan]患者费用明细 - {summary.patient_name}[/bold cyan]")
        console.print(f"患者ID: {summary.patient_id}")
        console.print(f"科室: {summary.dept}")
        console.print(f"入院日期: {summary.admission_date}")
        console.print(f"住院天数: {summary.days_in_hospital} 天")
        console.print(f"医嘱条数: {summary.order_count}")

        # 显示DRG信息
        console.print(f"\n[bold]DRG信息[/bold]")
        console.print(f"DRG编码: {summary.drg_code or '未指定'}")
        console.print(f"DRG名称: {summary.drg_name or '未指定'}")
        console.print(f"DRG支付标准: ¥{summary.drg_standard:,.2f}")

        # 显示费用信息
        console.print(f"\n[bold]费用信息[/bold]")
        console.print(f"当前在途成本: ¥{summary.total_cost:,.2f}")

        remaining = summary.drg_standard - summary.total_cost
        if remaining >= 0:
            console.print(f"剩余额度: ¥{remaining:,.2f}")
        else:
            console.print(f"[red]已超支: ¥{-remaining:,.2f}[/red]")

        # 显示消耗比例
        ratio = summary.consumption_ratio
        ratio_color = "green" if ratio < 0.7 else "yellow" if ratio < 0.9 else "red"
        console.print(f"消耗比例: [{ratio_color}]{ratio:.1%}[/{ratio_color}]")

        # 费用分类明细
        if summary.category_costs:
            if detail:
                # 文本柱状图版本
                console.print(f"\n[bold]费用分类明细（文本柱状图）[/bold]")
                max_cost = max(summary.category_costs.values())
                max_bar_width = 40
                for category, cost in sorted(summary.category_costs.items(), key=lambda x: -x[1]):
                    bar_len = int((cost / max_cost) * max_bar_width) if max_cost > 0 else 0
                    bar_str = "█" * bar_len + "░" * (max_bar_width - bar_len)
                    pct = (cost / summary.total_cost * 100) if summary.total_cost > 0 else 0
                    console.print(f"  [cyan]{category}[/cyan]: {bar_str} ¥{cost:,.2f} ({pct:.1f}%)")
            else:
                console.print(f"\n[bold]费用分类明细[/bold]")
                category_table = Table(box=box.ROUNDED)
                category_table.add_column("类别", style="cyan")
                category_table.add_column("金额", justify="right", style="yellow")

                for category, cost in sorted(summary.category_costs.items(), key=lambda x: -x[1]):
                    category_table.add_row(category, f"¥{cost:,.2f}")

                console.print(category_table)

        # CSV导出
        if export_csv:
            try:
                with open(export_csv, "w", newline="", encoding="utf-8-sig") as f:
                    writer = csv.writer(f)
                    # 写入基本信息
                    writer.writerow(["患者费用明细"])
                    writer.writerow(["患者ID", summary.patient_id])
                    writer.writerow(["患者姓名", summary.patient_name])
                    writer.writerow(["科室", summary.dept])
                    writer.writerow(["入院日期", summary.admission_date])
                    writer.writerow(["住院天数", summary.days_in_hospital])
                    writer.writerow(["DRG编码", summary.drg_code or "未指定"])
                    writer.writerow(["DRG名称", summary.drg_name or "未指定"])
                    writer.writerow(["DRG支付标准", f"{summary.drg_standard:,.2f}"])
                    writer.writerow(["当前在途成本", f"{summary.total_cost:,.2f}"])
                    writer.writerow(["消耗比例", f"{summary.consumption_ratio:.2%}"])
                    writer.writerow([])
                    # 写入费用分类
                    writer.writerow(["费用分类明细"])
                    writer.writerow(["类别", "金额", "占比"])
                    for category, cost in sorted(summary.category_costs.items(), key=lambda x: -x[1]):
                        pct = (cost / summary.total_cost * 100) if summary.total_cost > 0 else 0
                        writer.writerow([category, f"{cost:,.2f}", f"{pct:.1f}%"])
                    writer.writerow([])
                    # 写入医嘱明细
                    writer.writerow(["医嘱明细"])
                    writer.writerow(["日期", "项目名称", "类别", "单价", "数量", "总价"])
                    for order in summary.order_details:
                        writer.writerow([order.order_date, order.item_name, order.category,
                                        f"{order.unit_price:,.2f}", order.quantity, f"{order.total_price:,.2f}"])
                console.print(f"\n[green]✓ 已导出CSV至: {export_csv}[/green]")
            except Exception as e:
                console.print(f"[red]导出CSV失败: {str(e)}[/red]")

        # 预警状态
        alert = alert_engine.evaluate_patient(patient_id)
        if alert:
            console.print(f"\n[bold]预警状态[/bold]")
            if alert.level == "overbudget":
                console.print(f"[red bold]⚠ {alert.message}[/red bold]")
            elif alert.level == "critical":
                console.print(f"[yellow bold]⚡ {alert.message}[/yellow bold]")
            else:
                console.print(f"[yellow]⚓ {alert.message}[/yellow]")
        else:
            if alert:
                # --alert 参数时，患者无预警则直接退出
                console.print(f"[green]✓ 患者 {summary.patient_name} 暂无预警[/green]")
                return
            console.print(f"\n[green]✓ 暂无预警[/green]")

    except Exception as e:
        console.print(f"[red]错误: {str(e)}[/red]")
        sys.exit(1)


@cli.command(name="dept-summary")
@click.option("--dept", "-d", required=True, help="科室名称")
@click.option("--config", "-c", default="config.yaml", help="配置文件路径")
@click.option("--top", "-t", type=int, default=0, help="显示费用最高的前N名患者（0=显示全部）")
def dept_summary(dept: str, config: str, top: int):
    """查询科室患者费用汇总

    显示指定科室所有患者的费用汇总表，支持按费用排序显示前N名。
    """
    try:
        drg_loader, his_adapter, cost_engine, alert_engine = init_components(config)

        # 获取科室患者列表
        patient_ids = his_adapter.get_patients_by_dept(dept)

        if not patient_ids:
            available_depts = his_adapter.get_depts()
            console.print(f"[red]错误: 未找到科室: {dept}[/red]")
            console.print(f"可用科室: {', '.join(available_depts)}")
            sys.exit(1)

        # 收集所有患者汇总数据
        patient_summaries = []
        total_cost = 0.0
        total_standard = 0.0
        alert_count = 0

        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            TaskProgressColumn(),
            console=console,
        ) as progress:
            task = progress.add_task(f"[cyan]计算 {dept} 科室患者费用...", total=len(patient_ids))

            for pid in patient_ids:
                summary = cost_engine.get_cost_summary(pid)
                progress.advance(task)
                if summary is None:
                    continue

                total_cost += summary.total_cost
                total_standard += summary.drg_standard
                patient_summaries.append(summary)

                ratio = summary.consumption_ratio
                if ratio >= 0.7:
                    alert_count += 1

        # 按费用排序
        patient_summaries.sort(key=lambda x: x.total_cost, reverse=True)

        # 应用 top 过滤
        if top > 0:
            patient_summaries = patient_summaries[:top]

        # 创建科室汇总表
        title_suffix = f"（前{top}名）" if top > 0 else f"（共{len(patient_ids)}人）"
        table = Table(title=f"科室费用汇总 - {dept}{title_suffix}", box=box.ROUNDED)
        table.add_column("患者ID", style="cyan")
        table.add_column("患者姓名", style="green")
        table.add_column("住院天数", justify="right")
        table.add_column("当前费用", justify="right", style="yellow")
        table.add_column("DRG标准", justify="right", style="blue")
        table.add_column("消耗比例", justify="right")
        table.add_column("预警", style="red")

        for summary in patient_summaries:
            ratio = summary.consumption_ratio
            ratio_str = f"{ratio:.1%}"

            # 根据消耗比例设置颜色
            if ratio >= 1.0:
                ratio_str = f"[red]{ratio_str}[/red]"
            elif ratio >= 0.9:
                ratio_str = f"[yellow]{ratio_str}[/yellow]"
            elif ratio >= 0.7:
                ratio_str = f"[yellow]{ratio_str}[/yellow]"

            # 预警标记
            alert_mark = "⚠" if ratio >= 0.7 else ""

            table.add_row(
                summary.patient_id,
                summary.patient_name,
                str(summary.days_in_hospital),
                f"¥{summary.total_cost:,.0f}",
                f"¥{summary.drg_standard:,.0f}",
                ratio_str,
                alert_mark
            )

        console.print(table)

        # 显示汇总统计
        console.print(f"\n[bold]科室统计[/bold]")
        console.print(f"患者总数: {len(patient_ids)}")
        console.print(f"总在途成本: ¥{total_cost:,.2f}")
        console.print(f"总DRG标准: ¥{total_standard:,.2f}")

        avg_ratio = total_cost / total_standard if total_standard > 0 else 0
        console.print(f"平均消耗比例: {avg_ratio:.1%}")
        console.print(f"预警患者数: {alert_count}")

    except Exception as e:
        console.print(f"[red]错误: {str(e)}[/red]")
        sys.exit(1)


@cli.command()
@click.option("--config", "-c", default="config.yaml", help="配置文件路径")
@click.option("--level", "-l", type=click.Choice(["warning", "critical", "overbudget"]), help="按预警级别过滤")
@click.option("--dept", "-d", help="按科室过滤")
@click.option("--export-json", "-j", help="导出预警列表为JSON文件路径")
@click.option("--export-csv", help="导出预警列表为CSV文件路径")
@click.option("--watch", "-w", is_flag=True, help="持续监控模式，每隔指定秒数刷新一次")
@click.option("--interval", type=int, default=10, help="持续监控模式刷新间隔秒数（默认10秒）")
def alerts(config: str, level: Optional[str], dept: Optional[str], export_json: Optional[str], export_csv: Optional[str], watch: bool, interval: int):
    """显示当前所有预警列表

    显示所有触发预警的患者信息，支持按级别和科室过滤。
    支持导出为JSON或CSV格式，支持持续监控模式。
    """
    try:
        # 导出功能的辅助函数
        def get_filtered_alerts(alert_eng):
            """获取过滤后的预警列表"""
            if dept:
                alert_list = alert_eng.get_alerts_by_dept(dept)
            else:
                alert_list = alert_eng.get_all_alerts()

            if level:
                alert_list = [a for a in alert_list if a.level == level]
            return alert_list

        def render_alerts_table(alert_list: List, summary: dict) -> Table:
            """渲染预警列表表格"""
            table = Table(title=f"预警列表 (共 {len(alert_list)} 条)", box=box.ROUNDED)
            table.add_column("级别", style="red", width=12)
            table.add_column("患者ID", style="cyan")
            table.add_column("患者姓名", style="green")
            table.add_column("科室", style="blue")
            table.add_column("消耗比例", justify="right")
            table.add_column("预警信息", style="yellow")

            for alert in alert_list:
                level_mark = {
                    "overbudget": "[red]超支[/red]",
                    "critical": "[yellow]严重[/yellow]",
                    "warning": "[yellow]警告[/yellow]"
                }.get(alert.level, alert.level)

                ratio_str = f"[red]{alert.ratio:.1%}[/red]" if alert.ratio >= 1.0 else f"[yellow]{alert.ratio:.1%}[/yellow]"

                table.add_row(
                    level_mark,
                    alert.patient_id,
                    alert.patient_name,
                    alert.dept,
                    ratio_str,
                    alert.message[:50] + "..." if len(alert.message) > 50 else alert.message
                )
            return table

        def export_alerts_to_json(alert_list: List, filepath: str):
            """导出预警列表到JSON文件"""
            data = []
            for alert in alert_list:
                data.append({
                    "patient_id": alert.patient_id,
                    "patient_name": alert.patient_name,
                    "dept": alert.dept,
                    "cost": alert.cost,
                    "standard": alert.standard,
                    "ratio": alert.ratio,
                    "level": alert.level,
                    "message": alert.message,
                    "timestamp": alert.timestamp
                })
            with open(filepath, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            console.print(f"[green]✓ 已导出JSON至: {filepath}[/green]")

        def export_alerts_to_csv(alert_list: List, filepath: str):
            """导出预警列表到CSV文件"""
            with open(filepath, "w", newline="", encoding="utf-8-sig") as f:
                writer = csv.writer(f)
                # 写入表头
                writer.writerow(["级别", "患者ID", "患者姓名", "科室", "当前费用", "DRG标准", "消耗比例", "预警信息", "时间"])
                for alert in alert_list:
                    writer.writerow([
                        alert.level,
                        alert.patient_id,
                        alert.patient_name,
                        alert.dept,
                        f"{alert.cost:,.2f}",
                        f"{alert.standard:,.2f}",
                        f"{alert.ratio:.2%}",
                        alert.message,
                        alert.timestamp
                    ])
            console.print(f"[green]✓ 已导出CSV至: {filepath}[/green]")

        # 初始化组件
        drg_loader, his_adapter, cost_engine, alert_engine = init_components(config)

        # 获取预警列表
        alert_list = get_filtered_alerts(alert_engine)
        summary = alert_engine.get_alert_summary()

        # 处理导出
        if export_json:
            export_alerts_to_json(alert_list, export_json)

        if export_csv:
            export_alerts_to_csv(alert_list, export_csv)

        # 如果只是导出模式，不显示表格
        if export_json or export_csv:
            if not alert_list:
                console.print("[yellow]无预警数据可导出[/yellow]")
            return

        # 持续监控模式
        if watch:
            console.print(f"[cyan]持续监控模式已启动，每 {interval} 秒刷新一次，按 Ctrl+C 退出[/cyan]\n")

            with Live(console=console, refresh_per_second=1) as live:
                while True:
                    # 重新加载数据
                    drg_loader, his_adapter, cost_engine, alert_engine = init_components(config)
                    alert_list = get_filtered_alerts(alert_engine)
                    summary = alert_engine.get_alert_summary()

                    # 构建布局
                    layout = Layout()

                    # 预警统计面板
                    stats_panel = Panel(
                        f"[bold]总预警数:[/bold] {summary['total']}\n"
                        + "".join([
                            f"[bold]{lvl}:[/bold] {count}  "
                            for lvl, count in summary.get('by_level', {}).items()
                        ]),
                        title="预警统计",
                        border_style="cyan"
                    )

                    # 预警列表表格
                    alert_table = render_alerts_table(alert_list, summary)

                    # 组装布局
                    layout.split_column(
                        Layout(stats_panel, size=3),
                        Layout(alert_table)
                    )

                    live.update(layout)
                    time.sleep(interval)
        else:
            # 普通模式：显示预警统计
            console.print(f"\n[bold cyan]预警统计[/bold cyan]")
            console.print(f"总预警数: {summary['total']}")
            if summary['by_level']:
                for lvl, count in summary['by_level'].items():
                    lvl_color = "red" if lvl == "overbudget" else "yellow"
                    console.print(f"  [{lvl_color}]{lvl}[/{lvl_color}]: {count}")

            if not alert_list:
                console.print("\n[green]✓ 暂无预警[/green]")
                return

            # 创建预警列表
            console.print(f"\n[bold]预警列表[/bold]")
            table = render_alerts_table(alert_list, summary)
            console.print(table)

    except KeyboardInterrupt:
        console.print("\n[yellow]监控已停止[/yellow]")
    except Exception as e:
        console.print(f"[red]错误: {str(e)}[/red]")
        sys.exit(1)


@cli.command(name="import-drg")
@click.option("--file", "-f", required=True, help="DRG权重表文件路径 (CSV/Excel)")
@click.option("--config", "-c", default="config.yaml", help="配置文件路径")
@click.option("--dry-run", is_flag=True, help="仅验证数据，不写入")
def import_drg(file: str, config: str, dry_run: bool):
    """导入DRG权重表数据

    从CSV或Excel文件导入DRG权重表，显示数据质量报告。
    """
    try:
        from pathlib import Path

        config_data = load_config(config)
        drg_loader = DRGWeightLoader(config_data)

        path = Path(file)
        if not path.exists():
            console.print(f"[red]错误: 文件不存在: {file}[/red]")
            sys.exit(1)

        console.print(f"\n[bold cyan]导入DRG权重表[/bold cyan]")
        console.print(f"文件: {file}")
        if dry_run:
            console.print(f"[yellow]⚠ 干运行模式：仅验证数据[/yellow]")

        # 根据扩展名选择加载方式
        ext = path.suffix.lower()
        if ext in [".csv"]:
            drg_table = drg_loader.load_from_csv(file)
        elif ext in [".xlsx", ".xls"]:
            drg_table = drg_loader.load_from_excel(file)
        else:
            console.print(f"[red]错误: 不支持的文件格式: {ext}[/red]")
            console.print(f"支持的格式: .csv, .xlsx, .xls")
            sys.exit(1)

        total_records = len(drg_table.records) if drg_table else 0

        # 验证数据
        valid_records = []
        invalid_records = []
        for record in (drg_table.records if drg_table else []):
            if record.code and record.weight > 0:
                valid_records.append(record)
            else:
                invalid_records.append(record)

        # 输出报告
        console.print(f"\n[bold]数据质量报告[/bold]")
        console.print(f"总记录数: {total_records}")
        console.print(f"[green]有效记录数: {len(valid_records)}[/green]")
        if invalid_records:
            console.print(f"[red]无效记录数: {len(invalid_records)}[/red]")
            for r in invalid_records[:5]:
                reason = "code为空" if not r.code else f"weight={r.weight}无效"
                console.print(f"  - {r.code or '(空)'}: {reason}")
            if len(invalid_records) > 5:
                console.print(f"  ... 还有 {len(invalid_records) - 5} 条")

        if drg_table and drg_table.version:
            console.print(f"版本: {drg_table.version}")
        if drg_table and drg_table.region:
            console.print(f"地区: {drg_table.region}")

        # DRG组信息
        if valid_records:
            console.print(f"\n[bold]DRG组摘要[/bold]")
            weights = [r.weight for r in valid_records]
            console.print(f"权重范围: {min(weights):.2f} ~ {max(weights):.2f}")
            console.print(f"平均权重: {sum(weights) / len(weights):.2f}")

        if dry_run:
            console.print(f"\n[yellow]✓ 干运行完成，数据未写入[/yellow]")
        else:
            # 保存到配置中的路径
            console.print(f"\n[green]✓ DRG权重表加载成功[/green]")

    except Exception as e:
        console.print(f"[red]错误: {str(e)}[/red]")
        sys.exit(1)


@cli.command(name="import-orders")
@click.option("--file", "-f", required=True, help="HIS医嘱数据文件路径 (CSV/Excel)")
@click.option("--config", "-c", default="config.yaml", help="配置文件路径")
@click.option("--dry-run", is_flag=True, help="仅验证数据，不写入")
def import_orders(file: str, config: str, dry_run: bool):
    """导入HIS医嘱数据

    从CSV或Excel文件导入HIS医嘱数据，显示数据质量报告。
    """
    try:
        from pathlib import Path

        config_data = load_config(config)
        his_adapter = HISDataAdapter()

        path = Path(file)
        if not path.exists():
            console.print(f"[red]错误: 文件不存在: {file}[/red]")
            sys.exit(1)

        console.print(f"\n[bold cyan]导入HIS医嘱数据[/bold cyan]")
        console.print(f"文件: {file}")
        if dry_run:
            console.print(f"[yellow]⚠ 干运行模式：仅验证数据[/yellow]")

        # 根据扩展名选择加载方式
        ext = path.suffix.lower()
        if ext in [".csv"]:
            orders = his_adapter.load_orders_from_csv(file)
        elif ext in [".xlsx", ".xls"]:
            orders = his_adapter.load_orders_from_excel(file)
        else:
            console.print(f"[red]错误: 不支持的文件格式: {ext}[/red]")
            console.print(f"支持的格式: .csv, .xlsx, .xls")
            sys.exit(1)

        total_records = len(orders)

        # 验证数据
        valid_orders, errors = his_adapter.validate_orders()

        # 输出报告
        console.print(f"\n[bold]数据质量报告[/bold]")
        console.print(f"总记录数: {total_records}")
        console.print(f"[green]有效记录数: {len(valid_orders)}[/green]")

        invalid_count = total_records - len(valid_orders)
        if invalid_count > 0:
            console.print(f"[red]无效记录数: {invalid_count}[/red]")
            # 按错误类型分组统计
            error_types = {}
            for err in errors:
                # 提取错误类型
                key = err.split(":")[1].strip() if ":" in err else err
                error_types[key] = error_types.get(key, 0) + 1
            for err_type, count in sorted(error_types.items(), key=lambda x: -x[1])[:5]:
                console.print(f"  - {err_type}: {count}")
            if len(errors) > 5:
                console.print(f"  ... 还有 {len(set(errors)) - 5} 种错误类型")

        # 患者统计
        patient_ids = his_adapter.get_patient_ids()
        console.print(f"\n[bold]患者统计[/bold]")
        console.print(f"患者人数: {len(patient_ids)}")

        # 科室分布
        depts = his_adapter.get_depts()
        if depts:
            console.print(f"涉及科室: {', '.join(depts)}")

        # 费用范围
        if valid_orders:
            total_prices = [o.total_price for o in valid_orders]
            console.print(f"费用范围: ¥{min(total_prices):,.2f} ~ ¥{max(total_prices):,.2f}")
            console.print(f"费用总计: ¥{sum(total_prices):,.2f}")

        # DRG编码覆盖
        drg_codes = set(o.drg_code for o in valid_orders if o.drg_code)
        if drg_codes:
            console.print(f"涉及DRG编码数: {len(drg_codes)}")

        if dry_run:
            console.print(f"\n[yellow]✓ 干运行完成，数据未写入[/yellow]")
        else:
            console.print(f"\n[green]✓ HIS医嘱数据加载成功[/green]")

    except Exception as e:
        console.print(f"[red]错误: {str(e)}[/red]")
        sys.exit(1)


@cli.group()
@click.option("--env", "-e", type=click.Choice(["dev", "prod"]), default=None, help="切换配置环境 (dev/prod)")
@click.pass_context
def config(ctx, env):
    """配置管理命令

    显示、修改和保存配置。
    """
    # 存储环境信息到上下文
    ctx.ensure_object(dict)
    ctx.obj["env"] = env

    # 根据环境选择配置文件
    if env:
        config_path = f"config.{env}.yaml"
    else:
        config_path = "config.yaml"

    # 初始化配置管理器
    from src.config_manager import init_config_manager
    ctx.obj["config_manager"] = init_config_manager(config_path)


@config.command(name="show")
@click.option("--key", "-k", help="显示特定配置项（支持点分隔的嵌套访问）")
@click.pass_context
def config_show(ctx, key):
    """显示当前配置项

    不带参数时显示所有配置项，带 --key 参数时显示指定项。
    """
    config_manager = ctx.obj["config_manager"]

    if key:
        # 显示特定配置项
        value = config_manager.get(key)
        if value is not None:
            console.print(f"[cyan]{key}[/cyan] = [green]{value}[/green]")
        else:
            console.print(f"[yellow]配置项 '{key}' 不存在[/yellow]")
    else:
        # 显示所有配置项
        console.print("\n[bold cyan]当前配置[/bold cyan]\n")

        all_config = config_manager.get_all()

        # 使用表格展示
        table = Table(box=box.ROUNDED)
        table.add_column("配置项", style="cyan")
        table.add_column("值", style="green")

        def flatten_dict(d: dict, prefix: str = "") -> list:
            """将嵌套字典展平为列表"""
            items = []
            for k, v in d.items():
                full_key = f"{prefix}.{k}" if prefix else k
                if isinstance(v, dict):
                    items.extend(flatten_dict(v, full_key))
                else:
                    items.append((full_key, str(v)))
            return items

        for config_key, value in flatten_dict(all_config):
            table.add_row(config_key, value)

        console.print(table)


@config.command(name="set-threshold")
@click.option("--level", "-l", required=True, type=click.Choice(["warning", "critical", "overbudget"]), help="预警级别")
@click.option("--value", "-v", required=True, type=float, help="阈值（0.0-2.0）")
@click.pass_context
def config_set_threshold(ctx, level, value):
    """修改预警阈值

    运行时修改指定预警级别的阈值，修改仅影响内存。
    使用 'config save' 保存到文件。
    """
    config_manager = ctx.obj["config_manager"]

    # 验证阈值范围
    if value < 0 or value > 2.0:
        console.print(f"[red]错误: 阈值必须在 0.0-2.0 范围内[/red]")
        return

    # 构建配置键
    threshold_key = f"alert_thresholds.{level}"

    # 获取旧值
    old_value = config_manager.get(threshold_key)

    # 设置新值
    config_manager.set(threshold_key, value)

    # 显示结果
    console.print(f"[green]✓ 已修改预警阈值[/green]")
    console.print(f"  级别: [cyan]{level}[/cyan]")
    console.print(f"  原值: {old_value}")
    console.print(f"  新值: [yellow]{value}[/yellow]")
    console.print(f"\n[yellow]注意: 修改仅影响内存，使用 'config save' 保存到文件[/yellow]")


@config.command(name="set")
@click.option("--key", "-k", required=True, help="配置项（支持点分隔的嵌套访问）")
@click.option("--value", "-v", required=True, help="配置值")
@click.pass_context
def config_set(ctx, key, value):
    """修改任意配置项

    运行时修改指定配置项的值，修改仅影响内存。
    使用 'config save' 保存到文件。
    """
    config_manager = ctx.obj["config_manager"]

    # 尝试类型转换
    original_value = value
    if value.replace(".", "", 1).replace("-", "", 1).isdigit():
        if "." in value:
            value = float(value)
        else:
            value = int(value)

    # 获取旧值
    old_value = config_manager.get(key)

    # 设置新值
    config_manager.set(key, value)

    # 显示结果
    console.print(f"[green]✓ 已修改配置项[/green]")
    console.print(f"  配置项: [cyan]{key}[/cyan]")
    console.print(f"  原值: {old_value}")
    console.print(f"  新值: [yellow]{original_value}[/yellow] ({type(value).__name__})")
    console.print(f"\n[yellow]注意: 修改仅影响内存，使用 'config save' 保存到文件[/yellow]")


@config.command(name="save")
@click.option("--file", "-f", help="保存到的配置文件路径（默认使用当前加载的配置文件）")
@click.pass_context
def config_save(ctx, file):
    """保存当前配置到文件

    将当前内存中的配置写回配置文件。
    """
    config_manager = ctx.obj["config_manager"]

    success = config_manager.save_config(file)

    if success:
        save_path = file or "config.yaml"
        console.print(f"[green]✓ 配置已保存到: {save_path}[/green]")
    else:
        console.print(f"[red]错误: 保存配置失败[/red]")


@config.command(name="list")
@click.pass_context
def config_list(ctx):
    """列出所有配置项（与 show 命令相同）

    显示所有可用的配置项及其当前值。
    """
    config_manager = ctx.obj["config_manager"]

    console.print("\n[bold cyan]可用配置项[/bold cyan]\n")

    all_config = config_manager.get_all()

    # 使用表格展示
    table = Table(box=box.ROUNDED)
    table.add_column("配置项", style="cyan")
    table.add_column("值", style="green")

    def flatten_dict(d: dict, prefix: str = "") -> list:
        """将嵌套字典展平为列表"""
        items = []
        for k, v in d.items():
            full_key = f"{prefix}.{k}" if prefix else k
            if isinstance(v, dict):
                items.extend(flatten_dict(v, full_key))
            else:
                items.append((full_key, str(v)))
        return items

    for config_key, value in flatten_dict(all_config):
        table.add_row(config_key, value)

    console.print(table)


@cli.group()
def logs():
    """日志查看命令"""
    pass


@logs.command(name="api")
@click.option("--lines", "-n", default=50, help="显示最近N行日志")
@click.option("--follow", "-f", is_flag=True, help="持续跟踪日志（类似 tail -f）")
def logs_api(lines: int, follow: bool):
    """查看API请求日志 (data/api.log)

    显示API请求日志，支持持续跟踪模式。
    """
    import io
    log_file = Path("data/api.log")

    if not log_file.exists():
        console.print(f"[yellow]日志文件不存在: {log_file}[/yellow]")
        console.print("[cyan]提示: 启动API服务后才会生成日志文件[/cyan]")
        return

    def render_log_line(line: str) -> str:
        """格式化单条日志为可读字符串"""
        try:
            entry = json.loads(line)
            timestamp = entry.get("timestamp", "")
            method = entry.get("method", "")
            path = entry.get("path", "")
            status = entry.get("status_code", "")
            duration = entry.get("duration_ms", "")

            # 状态码颜色
            if status >= 500:
                status_str = f"[red]{status}[/red]"
            elif status >= 400:
                status_str = f"[yellow]{status}[/yellow]"
            elif status >= 200:
                status_str = f"[green]{status}[/green]"
            else:
                status_str = str(status)

            return f"[dim]{timestamp}[/dim] {method:7} {status_str} {duration:>10}ms  {path}"
        except json.JSONDecodeError:
            return f"[dim]{line.strip()}[/dim]"

    try:
        if follow:
            # 持续跟踪模式
            console.print(f"[cyan]持续跟踪日志 (Ctrl+C 退出)...[/cyan]\n")
            with open(log_file, "r", encoding="utf-8") as f:
                # 先显示最后N行
                all_lines = f.readlines()
                for line in all_lines[-lines:]:
                    console.print(render_log_line(line))

                # 然后持续跟踪新内容
                while True:
                    line = f.readline()
                    if line:
                        console.print(render_log_line(line))
                    time.sleep(0.5)
        else:
            # 普通模式：显示最后N行
            with open(log_file, "r", encoding="utf-8") as f:
                all_lines = f.readlines()

            total_lines = len(all_lines)
            start_idx = max(0, total_lines - lines)

            console.print(f"[bold cyan]API请求日志[/bold cyan] - 共 {total_lines} 条记录，显示最后 {lines} 条\n")

            for line in all_lines[start_idx:]:
                console.print(render_log_line(line))

    except KeyboardInterrupt:
        console.print("\n[yellow]已停止跟踪[/yellow]")
    except Exception as e:
        console.print(f"[red]读取日志失败: {str(e)}[/red]")


if __name__ == "__main__":
    cli()