"""Workflow descriptions returned to AI tools; wording mirrors the live detail pages."""

APPEAL = ('交付后 3 天内在结果页申诉，2 个工作日内答复',
          'Appeal on the result page within 3 days of delivery; we reply within 2 business days')

DETAILS = {
    'content-review': {
        'scene': ('商品上新', 'New launches'),
        'summary': ('按设计规范和合规规则审核商品或场景图片：测量物体之间的安全距离，并对法务合规、措辞、平台规则、设计常识逐项给出是否符合。',
                    'Reviews product and scene images against design specs and compliance rules: measures safety distances between objects and gives a pass or fail for each legal, wording, platform and design rule.'),
        'unit': ('每张图一份审核报告', 'One review report per image'),
        'price': ('10 credits / 图（占位价）', '10 credits / image (placeholder price)'),
        'inputs': (('一组图片，最多 20 张；png、jpg、webp，单张小于 20 MB',
                    '品类：吸奶器、婴幼儿、家纺、家居、喂养、服纺、护肤、孕产、快消（选一个）',
                    '审核规范：平台通用规范；暂不支持上传自己的规范'),
                   ('A set of images, up to 20; png, jpg or webp, each under 20 MB',
                    'Category (pick one): breast pumps, baby products, home textiles, home goods, feeding, apparel, skincare, maternity, FMCG',
                    "Review standard: the platform's general standard; uploading your own standard isn't supported yet")),
        'deliverable': ('每张图一份审核报告：只列“不符合”和“无法判断”的条目，写明类别、依据说明和问题位置（文字问题引用原文，画面问题在图上标出）；没有条目的类别写“未发现问题”，报告底部写本次覆盖范围；一批图另附一份汇总表（CSV）。',
                        'One review report per image listing only "Fail" and "Undetermined" items, each with its category, basis and where the problem is (text problems quote the text; image problems are marked on the image). Categories with no items say "No issues found", and the report ends with what this review covered. Each batch also gets a summary sheet (CSV).'),
        'counts_as': ('一张审核完成的图的报告', 'The report for one fully reviewed image'),
        'not_charged': ('图片无法读取、格式不支持或超过 20 MB；图里没有可审核的内容；审核出错或被取消；这张图一条规则都没能审。这些图标“不合格 · 未计费”',
                        "The image can't be read, its format isn't supported or it's over 20 MB; it has no reviewable content; the review errored or was cancelled; or no rule could be checked on it. These images are marked \"Not qualified · not charged\""),
        'enterprise_knowledge': ('暂不支持上传自己的规范，按平台通用规范审核',
                                 "Uploading your own standard isn't supported yet; images are reviewed against the platform's general standard"),
        'not_done': ('不修改图片；本期不识别材质；合规结论只依据平台规则库，不构成法律意见。',
                     "It doesn't edit images and doesn't recognize materials yet. Compliance results rely only on the platform rule base and are not legal advice."),
    },
    'storyboard': {
        'scene': ('社媒与广告素材', 'Social and ad creatives'),
        'summary': ('只给商品资料和卖点，交付一整套商品视频素材：故事板与参考画面、产品六视图、15 秒视频。',
                    'From product details and selling points only, deliver a full video kit: storyboard with reference frames, six product views and a 15s video.'),
        'unit': ('每套', 'One set'),
        'price': ('300 credits / 套（占位价）', '300 credits / set (placeholder price)'),
        'inputs': (('商品图片和资料、主卖点', '投放平台、语言', '可选：品牌调性指南、禁用宣称词表（没有品牌指南时，按目标投放平台的通用风格生成）'),
                   ('Product images, details and main selling points', 'Ad platform and language',
                    "Optional: brand tone guidelines and a banned-claims list (without brand guidelines, the ad platform's general style is used)")),
        'deliverable': ('一整套，三类：故事板 PDF（附每帧画面）与参考画面、产品六视图、15 秒视频（MP4，默认 9:16）。',
                        'One set with three parts: a storyboard PDF (with every frame) and reference frames, six product views and a 15-second video (MP4, 9:16 by default).'),
        'counts_as': ('一整套素材：故事板与参考画面、产品六视图、15 秒视频',
                      'One full kit: a storyboard with reference frames, six product views and a 15-second video'),
        'not_charged': ('商品资料不足被退回；关键帧少于该场景最少数；视频无法播放或时长不符；整套缺任一类交付物',
                        "Returned because product materials are insufficient; fewer key frames than the scenario minimum; the video won't play or its length is wrong; or any part of the set is missing"),
        'not_done': ('不做实拍；不做超过 15 秒的视频。',
                     "It doesn't shoot live-action footage and doesn't make videos longer than 15 seconds."),
    },
    'data-collect': {
        'scene': ('证据收集与监测', 'Evidence and monitoring'),
        'summary': ('按你给的来源和条件，采集电商平台和社媒的公开数据，交付结构化数据集，每条记录都带出处。',
                    'Give the sources and filters; get public e-commerce and social data as a structured dataset with a source for every record.'),
        'unit': ('每条有效记录', 'One valid record'),
        'price': ('1 credit / 条（占位价）', '1 credit / record (placeholder price)'),
        'inputs': (('来源平台（首批：TikTok、Instagram、Reddit、Amazon、YouTube）', '关键词、店铺、商品链接或账号',
                    '时间范围、需要的字段、最多条数'),
                   ('Source platform (first release: TikTok, Instagram, Reddit, Amazon, YouTube)',
                    'Keywords, a shop, a product link or an account',
                    'Time range, the fields you need and the maximum number of records')),
        'deliverable': ('数据集（表格或 JSON），每条记录带原文出处和采集时间；附采集说明（有效、重复、缺失条数）。',
                        'A dataset (table or JSON) with the original source and collection time for every record, plus collection notes (valid, duplicate and missing counts).'),
        'counts_as': ('一条有效记录：去重、关键字段齐全、出处可追溯',
                      'One valid record: deduplicated, with complete key fields and a traceable source'),
        'not_charged': ('重复记录；缺关键字段的记录；0 条有效记录的运行',
                        'Duplicate records; records missing key fields; or a run with 0 valid records'),
        'not_done': ('不采集需要登录才能看到的数据；不采集个人隐私信息。',
                     "It doesn't collect data that requires sign-in to see, or personal private information."),
    },
    'ad-diagnosis': {
        'scene': ('广告投放监控与复盘', 'Ad monitoring and review'),
        'summary': ('读取你的广告报表，按广告域知识库的诊断方法找出问题，并给出调整建议。',
                    'Reads your ad reports, finds issues with the diagnosis methods in the ad knowledge base and suggests adjustments.'),
        'unit': ('每份诊断报告', 'One diagnosis report'),
        'price': ('200 credits / 份（占位价）', '200 credits / report (placeholder price)'),
        'inputs': (('广告报表导出文件（一期：Meta、TikTok；Amazon 后开）', '店铺和品类', '诊断周期、目标（例如 ROAS 或 CPA）'),
                   ('Exported ad report files (first release: Meta and TikTok; Amazon comes later)',
                    'Your shop and category', 'Diagnosis period and target (for example ROAS or CPA)')),
        'deliverable': ('一份诊断报告：按影响排序的问题清单、每个问题的依据、调整建议与预计影响；附可执行的调整清单（只读，不直接改）。',
                        'One diagnosis report: issues sorted by impact, the basis for each issue, suggested adjustments and expected impact, plus an actionable adjustment list (read-only; nothing is changed for you).'),
        'counts_as': ('一份诊断报告（一个广告账户、一个周期）', 'One diagnosis report (one ad account, one period)'),
        'not_charged': ('报表缺必需字段被退回；报告里没有任何有数据依据的问题',
                        'The report file is returned for missing required fields; or the report contains no issue backed by data'),
        'not_done': ('不直接改出价和预算。', "It doesn't change bids or budgets directly."),
    },
    'viral-remake': {
        'scene': ('社媒与广告素材', 'Social and ad creatives'),
        'summary': ('给一条营销平台上的爆款视频链接和自己的商品资料，按原视频的结构，复刻一条自己商品的投放视频。',
                    "Give a viral video link from a marketing platform and your product details; get an ad video for your product that follows the original video's structure."),
        'unit': ('每条视频', 'One video'),
        'price': ('300 credits / 条视频（占位价）', '300 credits / video (placeholder price)'),
        'inputs': (('参考视频链接：你对它有使用权，或只借鉴结构', '商品图片和资料、主卖点', '投放平台、语言',
                    '复刻场景（选一个）：商品直拍、品牌宣传片、网红二创、实拍素材生成、品牌 VLOG'),
                   ('A reference video link: you have the right to use it, or you only borrow its structure',
                    'Product images, details and main selling points', 'Ad platform and language',
                    'Remake scenario (pick one): product shots, brand film, influencer remix, live-action footage, brand vlog')),
        'deliverable': ('一条按参考视频结构、画面全部重做的视频（MP4，默认 9:16），附故事板与结构说明。',
                        "One video that follows the reference video's structure with every frame remade (MP4, 9:16 by default), plus a storyboard and structure notes."),
        'counts_as': ('一条复刻好的视频', 'One remade video'),
        'not_charged': ('参考链接打不开或时长超出范围被退回；视频无法播放或时长不符',
                        "The reference link won't open or its length is out of range, so it's returned; or the video won't play or its length is wrong"),
        'not_done': ('不搬运、不剪辑原视频素材。', "It doesn't copy or cut footage from the original video."),
    },
}


# (credits per result unit, still a placeholder). A placeholder price blocks listing.
PRICES = {'content-review': (10, True), 'storyboard': (300, True), 'data-collect': (1, True),
          'ad-diagnosis': (200, True), 'viral-remake': (300, True)}


def describe(slug, lang):
    """Pick one language; `lang` is 'zh' or 'en'."""
    index = 1 if lang == 'en' else 0
    item = DETAILS[slug]
    result = {key: value[index] for key, value in item.items() if key != 'inputs'}
    result['inputs'] = list(item['inputs'][index])
    result['appeal'] = APPEAL[index]
    return result
