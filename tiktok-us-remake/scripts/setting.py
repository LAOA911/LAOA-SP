"""Sample compatible US household locations and weather, once per coherent version."""
import argparse
import itertools
import json
import random
import secrets

# Season, outdoor condition, region, plausible visible cue, wardrobe guidance
WEATHER = {
    "spring_clear": ("春季","晴，约18°C","北卡罗来纳州皮德蒙特地区","门外草坪返青，窗边有普通日光","短袖棉上衣，室外加轻薄衬衫"),
    "spring_cloud": ("春季","阴，约14°C","俄勒冈州威拉米特河谷","天光均匀，浅绿新叶","细针织上衣，户外加轻夹克"),
    "spring_rain": ("春季","小雨，约12°C","华盛顿州普吉特湾地区","窗外木台阶微湿","室内薄卫衣，室外防水短外套"),
    "summer_sun": ("夏季","晴，约29°C","科罗拉多州前山地带","院子亮，屋檐下有正常阴影","透气棉质短袖，适合活动的下装"),
    "summer_cloud": ("夏季","多云，约25°C","密歇根州南部","院子树冠浓密，室内亮度平常","轻薄罗纹棉短袖或短袖衬衫"),
    "summer_wet": ("夏季","阵雨刚停，约26°C","佐治亚州北部","室外车道留有深色水痕","短袖棉麻上衣，户外穿防滑鞋"),
    "fall_sun": ("秋季","干爽晴天，约19°C","宾夕法尼亚州东南部","草地上几片褐叶","薄长袖配直筒牛仔裤"),
    "fall_cloud": ("秋季","阴，约11°C","俄亥俄州中部","门外落叶偏黄，日光较弱","棉质套头衫，室外叠穿轻夹克"),
    "fall_rain": ("秋季","细雨，约10°C","俄勒冈州西部","车道潮湿，屋檐偶有水滴","室内薄针织，户外防雨外套"),
    "winter_mild": ("冬季","温和晴天，约16°C","南加州沿海","屋外低角度日光，地面干燥","室内棉长袖，户外搭轻外套"),
    "winter_cloud": ("冬季","阴，约5°C","马里兰州中部","门外落叶树枝条稀疏","供暖室内穿薄针织，户外加保暖夹克"),
    "winter_snow": ("冬季","雪后，约零下3°C","明尼苏达州南部","车道边有少量积雪","供暖室内正常长袖，户外保暖外套与防滑靴"),
}


def sample(places,conditions,count,seed):
    if not places or not conditions or count<=0:
        raise ValueError("Provide compatible locations, weather and a positive number of versions.")
    pool=list(itertools.product(places,conditions))
    if count>len(pool):
        raise ValueError("Too few distinct pairs. Expand the compatible pool or reuse weather intentionally.")
    rng=random.Random(seed)
    rng.shuffle(pool)
    selected=[]
    for _ in range(count):
        # Prefer variety across seasons, locations and weather when multiple versions are requested.
        def reuse(pair):
            place,code=pair
            return (sum(WEATHER[code][0]==WEATHER[c][0] for _,c in selected),
                    sum(place==p for p,_ in selected),sum(code==c for _,c in selected))
        pair=min(pool,key=reuse)
        selected.append(pair)
        pool.remove(pair)
    result=[]
    for place,code in selected:
        season,weather,region,cue,clothing=WEATHER[code]
        result.append(dict(location=place,code=code,season=season,weather=weather,region=region,
                           optional_visible_cue=cue,wardrobe_start=clothing))
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--places",nargs="+",help="Mutually compatible household locations")
    p.add_argument("--conditions",nargs="+",choices=list(WEATHER))
    p.add_argument("--count",type=int,default=1)
    p.add_argument("--seed",type=int)
    p.add_argument("--list",action="store_true")
    a=p.parse_args()
    if a.list:
        print(json.dumps(WEATHER,ensure_ascii=False,indent=2))
        return
    seed=a.seed if a.seed is not None else secrets.randbits(48)
    versions=sample(list(dict.fromkeys(a.places or [])),list(dict.fromkeys(a.conditions or [])),a.count,seed)
    print(json.dumps(dict(seed=seed,versions=versions),ensure_ascii=False,indent=2))


if __name__=="__main__":
    try:
        main()
    except ValueError as e:
        raise SystemExit(str(e))
