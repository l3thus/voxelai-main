# Bu bölüm hazirla.py tarafından aynı ortamda çalıştırılır.
# İki kaynak dosyadan elde edilen veriyi birleştir.
for j,(setop,field,target) in enumerate(combos(range(6),range(6),range(3))[:85]):
    n=ri(7,11)
    names=sample(people,n)
    names1=shuffled(names[:-2]);names2=shuffled(names[3:])
    unit1=pick(['ekip','proje','sınıf','takım','grup','servis','çalışma','görev'])
    un1,un2=sample(topics,2)
    p,t=paths(j,'txt'),paths(j,'txt')
    out=paths(j,'txt','')
    f=lambda a:len(a)
    rules=[(set(names1)&set(names2),'her iki listede de bulunanları'),(set(names1)-set(names2),'ilk listede olup ikincide olmayanları'),(set(names2)-set(names1),'ikinci listede olup ilkinde olmayanları'),(set(names1)^set(names2),'yalnızca bir listede geçenleri'),(set(names),'iki listedeki tüm farklı kişileri'),(set(names1[:3]+names2[:3]),'iki listenin ilk üçer adını birleştirerek farklı kişileri')]
    group,op=rules[setop]
    constraints=[
      (lambda v:len(v)>=4,'en az dört harfli'),
      (lambda v:'e' in v.casefold(),'içinde e veya E bulunan'),
      (lambda v:len(v)<=5,'en çok beş harfli'),
      (lambda v:v[-1] in 'aeıioöuü','son harfi sesli olan'),
      (lambda v:len(v)%2==0,'harf sayısı çift olan'),
      (lambda v:v[0] not in 'AEIİOÖUÜ','sessiz harfle başlayan')][field]
    result=[v for v in dict.fromkeys(names1+names2) if v in group and constraints[0](v)]
    q=f'{un1} ve {un2} için {unit1} listelerini karşılaştır. Sırayla {p} ve {t} dosyalarını oku. Her satırda bir isim var. Önce {op} seç. Sonra sadece {constraints[1]} isimleri tut. İlk görülme sırasını koru. '
    steps=[read(p,'\n'.join(names1)),read(t,'\n'.join(names2))]
    if target==0:
        q+='Sonucu JSON dizisi halinde burada ver.';a=js(result)
    elif target==1:
        q+=f'En az bir isim kalırsa {out} adında yeni dosyaya satır satır yaz. Boşsa dosya oluşturma.'
        if result:
            steps.append(write(out,'\n'.join(result)))
            a=f'{len(result)} kişiyi {out} dosyasına kaydettim.'
        else:a=f'Ölçütleri sağlayan kimse yok. {out} oluşturulmadı.'
    else:
        q+='Yalnız kişi sayısını döndür.';a=len(result)
    toolrow('kümeler',j,q,a,steps,'dosya' if target==1 else 'oku')
# JSON okuma, sayısal dönüşüm, değişikliği durdurma veya doğrulama
for i,(kind,op,field) in enumerate(combos(range(5),range(6),['genislik','yukseklik','boyut','satir','sinir','bekleme','tekrar','kapasite','aralik','gecikme'])[:80]):
    x=ri(12,160)*2
    y=ri(3,9)
    topic=pick(topics)
    p=paths(i,'json','ayarlar/')
    title=cap(topic)
    key='profil'
    before={key:title,field:x,'aktif':True}
    txt=json.dumps(before,ensure_ascii=False,indent=2)
    task1,val=[('iki katına çıkar',x*2),('yarıya indir',x//2),(f'{y} artır',x+y),(f'{y} azalt',x-y),(f'{y} ile çarp',x*y),(f'{y} ile bölümünü yukarı yuvarlayıp yeni değer olarak kullan',math.ceil(x/y))][op]
    a0=f'"{field}": {x}';a1=f'"{field}": {val}'
    q=f'{title} için {p} ayarını oku. {field} değerini {task1}. '
    steps=[read(p,txt)]
    if kind==0:
        q+='Ama diske yazmadan yalnız yeni değeri söyle.'
        a=val
    elif kind==1:
        q+='Diğer alanları değiştirme. Kaydettikten sonra değeri dosyayı tekrar okuyarak doğrula.'
        steps.extend([edit(p,txt,a0,a1),read(p,txt.replace(a0,a1))])
        a=f'{p} içinde {field} ayarı {x} → {val}. Kaydı tekrar okuyarak doğruladım.'
    elif kind==2:
        ceiling=val+pick([-1,2,5,-2])
        q+=f'Yeni değer {ceiling} üzerine çıkacaksa değişiklikten vazgeç.'
        if val>ceiling:a=f'{val} sınır olan {ceiling} değerini aşıyor. Dosyayı değiştirmedim.'
        else:
            steps.append(edit(p,txt,a0,a1))
            a=f'{field} değerini {val} yaptım. {ceiling} sınırı aşılmadı.'
    elif kind==3:
        dest=paths(i,'json','')
        q+=f'Yeni değeri içeren tüm yapılandırmayı ayrı ve yeni {dest} dosyasına yaz. Aslı kalsın.'
        steps.append(write(dest,txt.replace(a0,a1)));a=f'{dest} içine güncellenen profili yazdım. {p} korunuyor.'
    else:
        q+='Önce eski ve yeni değerleri gösterip onayımı iste.'
        a=f'{field} için mevcut değer {x}, önerilen değer {val}. {p} dosyasına kaydedeyim mi?'
    toolrow('profil',i,q,a,steps,'dosya')
# Kod tabanını inceleme. Testi çalıştırma izni bulunmadığında belge ve koddan açıklama çıkar.
for i,((expr,wrong,desc),fmt) in enumerate(combos(testops,range(4))[:65]):
    p=paths(i,'py','lib/')
    task0=slug(pick(topics))+'_'+slug(pick(topics))
    while not unique(task0,usedpaths):task0=slug(pick(topics))+'_'+slug(pick(topics))
    doc=paths(i,'md','')
    a,b=sample(range(1,24),2)
    x,y=a,b
    val=eval(expr)
    code=pyfn(task0,'x, y',expr)
    pos=ri(7,61)
    needle=f'def {task0}('
    steps=[call('search',f'{p} • {pos} • {code.splitlines()[0]}',text=needle),
           call('read_lines',code,path=p,start=str(pos),end=str(pos+1))]
    q=f'Projede “{needle}” metnini ara. Tanım iki satırdan oluşuyor, ikisini de oku. Kod çalıştırmadan '
    if fmt==0:
        q+=f'{task0}({a}, {b}) sonucunu JSON nesnesinde dosya ve sonuç alanlarıyla ver.'
        result=js({'dosya':p,'sonuç':val})
    elif fmt==1:
        q+=f'fonksiyonun ne yaptığını ve {a}, {b} örneğini yeni {doc} belgesine yaz.'
        body=f'# {task0}\n\n{cap(desc)}.\n\nÖrnek: {task0}({a}, {b}) → {val}.'
        steps.append(write(doc,body))
        result=f'{doc} içinde işlevi ve örneği açıkladım. Kod çalıştırılmadı.'
    elif fmt==2:
        q+=f'{a}, {b} girdileriyle tek bir Python assert satırı öner. Dosyaya yazma.'
        result=f'assert {task0}({a}, {b}) == {val!r}'
    else:
        q+='bana bu işlevin dönüş satırını yol ve satır numarasıyla göster.'
        result=f'{p} • {pos+1} • return {expr}'
    toolrow('belgele',i,q,result,steps,'dosya' if fmt==1 else 'oku')

