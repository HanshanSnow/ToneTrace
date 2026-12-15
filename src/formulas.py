"""Bounded, scalar experiment formulas. No eval/exec, object access or imports."""
from __future__ import annotations

import ast
import keyword
import math
import operator
import re
import unicodedata
from functools import lru_cache

VARIABLES = ('主频','幅值','线性幅值','有效值','峰值','采样率','时长','点数','频率分辨率','温度','湿度')
SPECTRAL = {'频点幅值':1,'峰频':2,'峰电平':2,'区间有效值':2,'区间峰值':2}
BINARY = {ast.Add:operator.add,ast.Sub:operator.sub,ast.Mult:operator.mul,
          ast.Div:operator.truediv,ast.Pow:math.pow,ast.Mod:operator.mod}
BUILTINS = {'abs':abs,'sqrt':math.sqrt,'ln':math.log,'log10':math.log10,'exp':math.exp,
            'sin':math.sin,'cos':math.cos,'tan':math.tan,'asin':math.asin,'acos':math.acos,
            'atan':math.atan,'rad':math.radians,'deg':math.degrees,
            'db':lambda v:20*math.log10(abs(v)), 'linear':lambda v:math.pow(10,v/20),
            'min':min,'max':max,'round':lambda a,n:round(a,max(-12,min(12,int(n))))}
ARITY = {key:(2 if key in ('min','max','round') else 1) for key in BUILTINS} | SPECTRAL
RESERVED = set(ARITY) | set(VARIABLES) | {'pi','e','来源','录音文件','状态'}


def valid_name(name):
    if (not name.isidentifier() or name.startswith('_') or keyword.iskeyword(name) or
        unicodedata.normalize('NFKC',name)!=name or len(name)>20):
        raise ValueError(f'“{name}”不是有效的名称，请用中文或英文字母开头，最多 20 字')


def signature(label):
    if '(' not in label:
        valid_name(label)
        return label,()
    m=re.fullmatch(r'([^()]+)\(([^()]+)\)',label)
    if not m:
        raise ValueError('函数名示例：衰减(x, y)')
    name=m[1].strip()
    valid_name(name)
    args=tuple(x.strip() for x in m[2].split(','))
    if not 1<=len(args)<=6 or len(set(args))!=len(args):
        raise ValueError('函数需要 1–6 个不同的形参')
    for arg in args:
        valid_name(arg)
    return name,args


def check_tree(node,variables,arity):
    if isinstance(node,ast.Constant) and type(node.value) in (int,float):
        if not math.isfinite(float(node.value)):
            raise ValueError('数值超出范围')
    elif isinstance(node,ast.Name):
        if node.id not in variables:
            raise ValueError(f'“{node.id}”未定义或不是数值，请检查字段与计算顺序')
    elif isinstance(node,ast.BinOp) and type(node.op) in BINARY:
        check_tree(node.left,variables,arity)
        check_tree(node.right,variables,arity)
    elif isinstance(node,ast.UnaryOp) and isinstance(node.op,(ast.UAdd,ast.USub)):
        check_tree(node.operand,variables,arity)
    elif isinstance(node,ast.Call) and isinstance(node.func,ast.Name) and not node.keywords:
        name=node.func.id
        if name not in arity:
            raise ValueError(f'未知函数“{name}”，请先定义再使用')
        if len(node.args)!=arity[name]:
            raise ValueError(f'{name} 需要 {arity[name]} 个参数')
        for item in node.args:
            check_tree(item,variables,arity)
    else:
        raise ValueError('只允许数值、字段、四则运算、幂和已定义的函数调用')


@lru_cache(maxsize=64)
def compile_formulas(fields, formulas):
    occupied=set(RESERVED)
    variables=set(VARIABLES)|{'pi','e'}
    arity=dict(ARITY)
    for field in fields:
        valid_name(field.name)
        if field.name in occupied:
            raise ValueError(f'名称“{field.name}”重复或与内置变量冲突')
        occupied.add(field.name)
        if not field.text:
            variables.add(field.name)
    program=[]
    for c in formulas:
        try:
            name,args=signature(c.name)
            if name in occupied:
                raise ValueError(f'名称“{name}”重复或已被占用')
            if args and c.unit:
                raise ValueError('函数定义不需要单位，请在调用它的结果列填写单位')
            if not 0<len(c.expression)<=240:
                raise ValueError('表达式须为 1–240 个字符')
            node=ast.parse(c.expression.strip().replace('^','**'),mode='eval').body
            if sum(1 for _ in ast.walk(node))>96:
                raise ValueError('表达式过长，请拆分为多行')
            check_tree(node,variables|set(args),arity)
            program.append((name,args,node))
            occupied.add(name)
            if args:
                arity[name]=len(args)
            else:
                variables.add(name)
        except (SyntaxError,OverflowError,RecursionError):
            raise ValueError(f'“{c.name}”表达式语法错误或数值过大') from None
        except ValueError as exc:
            raise ValueError(f'“{c.name}”：{exc}') from None
    return tuple(program)


def required_environment(profile):
    needed=set()
    for name,args,node in compile_formulas(profile.fields,profile.formulas):
        for v in ast.walk(node):
            if isinstance(v,ast.Name) and v.id in ('温度','湿度') and v.id not in args:
                needed.add(v.id)
    return needed


def calculate(profile, values, spectral):
    env={'pi':math.pi,'e':math.e,**values}
    functions = {**BUILTINS,**spectral}
    defined={}
    results={}
    budget=4096

    def visit(node, local):
        nonlocal budget
        budget-=1
        if budget<0:
            raise ValueError('运算次数过多，请简化公式')
        if isinstance(node,ast.Name):
            if node.id not in local and node.id not in env:
                raise ValueError(f'请在报告信息中填写{node.id}')
            val=local[node.id] if node.id in local else env[node.id]
        elif isinstance(node,ast.Constant):
            val=float(node.value)
        elif isinstance(node,ast.BinOp):
            val=BINARY[type(node.op)](visit(node.left,local),visit(node.right,local))
        elif isinstance(node,ast.UnaryOp):
            val=visit(node.operand,local)*(-1 if isinstance(node.op,ast.USub) else 1)
        else:
            name=node.func.id
            args=[visit(x,local) for x in node.args]
            if name in defined:
                params,body=defined[name]
                val=visit(body,dict(zip(params,args,strict=True)))
            else:
                val=functions[name](*args)
        if not math.isfinite(val):
            raise ValueError('计算结果不是有限数')
        return float(val)

    for name,params,body in compile_formulas(profile.fields,profile.formulas):
        if params:
            defined[name]=(params,body)
        else:
            try:
                results[name]=env[name]=visit(body,{})
            except (ArithmeticError,ValueError,RecursionError) as exc:
                error = str(exc) if isinstance(exc, ValueError) and str(exc)!='math domain error' else '请检查除数、函数定义域或数值范围'
                raise ValueError(f'计算列“{name}”：{error}') from None
    return results
