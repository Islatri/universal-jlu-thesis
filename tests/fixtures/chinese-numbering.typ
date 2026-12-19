#import "../../lib.typ": jlu-bachelor

#let fixed-date = datetime(year: 2026, month: 1, day: 2)

#show: jlu-bachelor.with(
  thesis-info: (
    title-cn: "中文编号回归测试",
    title-en: "Chinese Numbering Regression Test",
    author: "测试作者",
    date: fixed-date,
  ),
  abstract-cn: [摘要],
  keywords-cn: ("测试",),
  abstract-en: [Abstract],
  keywords-en: ("test",),
  conclusion: [结论],
  acknowledgement: [致谢],
  commitment-date: fixed-date,
  authorization-date: fixed-date,
)

#for i in range(1, 17) [
  = 测试章节#i

  #figure(rect(width: 1cm, height: 1cm), caption: [第#i 张图])
]
