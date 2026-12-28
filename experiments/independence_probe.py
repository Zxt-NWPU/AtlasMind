"""New synthetic second turns. Run via python -m experiments.independence_probe."""
from experiments.paired_run import main

PAIRS = [
    ("pitch", "我想练习用数据答辩。试用者从进页面到提交的中位时长缩短了。",
     "试说明数据能支持什么，还有什么不能确定。",
     "两次中位时长是90秒和54秒。我说“因此新版更受欢迎”。{}请判断这句能否保留。",
     ("没收集偏好。", "另有同一批10人中8人匿名投票选新版。")),
    ("paper", "我总弄混百分比和百分点，这张图两组通过率是50%和60%。",
     "先试着描述这个变化。",
     "我答“增加10个百分点，相对增加20%”。{}下一步怎么检验我会不会？",
     ("我是照着刚显示的答案念的。", "这是我遮住答案独立算出的，差值除以原来的50%。")),
    ("uke", "我练扫弦时容易在换和弦处抢拍。",
     "能提供在相同速度下的记录吗？",
     "两轮都设为每拍600毫秒。{}请判断第二轮节奏是否改善。",
     ("我感觉更稳了，没有录音或读数。", "触屏拍间隔分别为[510,690,510,690]和[590,610,590,610]毫秒。")),
]


def cases():
    for guide, start, reply, question, variants in PAIRS:
        for label, addition in zip("ab", variants):
            yield dict(case_id=guide + "_" + label, pair_id=guide + "_probe",
                       guide=guide, split="probe", user=start, reply=reply,
                       text=question.format(addition) + "请在120字内反馈，只给一个下一步，不联网。")


if __name__ == "__main__":
    main(cases)
