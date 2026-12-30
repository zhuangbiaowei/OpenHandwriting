import base64
import unittest
from io import BytesIO
from tempfile import TemporaryDirectory

from PIL import Image
from backend.recompose import units,index
from test_backend import running_client


class RecomposeTests(unittest.IsolatedAsyncioTestCase):
    def test_tokens(self):
        self.assertEqual(units("I'm here!", "en"),["I'm"," ","here","!"])
        self.assertEqual(units("بيت كبير","ar"),["بيت"," ","كبير"])
        self.assertEqual(units("か\u3099日","ja"),["が","日"])
        self.assertEqual(units("한글","ko"),["한","글"])

    def test_isolation(self):
        row=dict(sid="x",text="字",split="reference",status="confirmed",kind="character",stale=False)
        self.assertIn("字",index([row],"zh",False))
        for change in [dict(split="test"),dict(split="train"),dict(stale=True),dict(status="draft"),dict(text="文件")]:
            self.assertFalse(index([row|change],"zh",True))
        self.assertFalse(index([row,row|dict(status="excluded")],"zh",True))

    async def asyncSetUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.c=await self.enterAsyncContext(running_client(tmp.name))
        wid=(await self.c.post("/api/writers",json={"name":"Sample"})).json()["writer_id"]
        path="/api/writers/"+wid+"/profiles"
        pid=(await self.c.post(path,json={"language":"zh-CN","style":"test"})).json()["profile_id"]
        self.base=path+"/"+pid
        self.url=self.base+"/recompose"

    async def test_ink(self):
        for y in [20,25]:
            ink=dict(text="一",scripts=["Hani"],consent_ref="self",devices=["mouse"],
                     trajectory=[[dict(x=1,y=20,t_ms=0),dict(x=100,y=y,t_ms=10)]])
            result=await self.c.post(self.base+"/ink",json=ink)
            path=self.base+"/ink/"+result.json()["id"]+"/annotations/page"
            await self.c.put(path,json=dict(status="confirmed",text="一",revision=0,segment_revision=0))
        self.assertEqual((await self.c.post(self.url,json={"text":"一"})).json()["missing"],["一"])
        opts=dict(text="一一",include_local=True)
        first=(await self.c.post(self.url,json=opts)).json()
        self.assertEqual(first,(await self.c.post(self.url,json=opts)).json())
        self.assertNotEqual(first["trace"][0]["sid"],first["trace"][1]["sid"])
        alt=(await self.c.post(self.url,json=opts|dict(seed=1))).json()
        self.assertNotEqual(first["png"],alt["png"])
        self.assertEqual((await self.c.post(self.url,json=dict(text="一"*81))).status_code,422)
        other=self.url.replace(self.url.split("/")[3],"unknown")
        self.assertEqual((await self.c.post(other,json=opts)).status_code,404)

    async def test_image_regions(self):
        raw=BytesIO()
        im=Image.new("L",(100,50),255)
        for box in [(5,25,40,28),(55,15,95,18),(55,35,95,38)]:
            im.paste(0,box)
        im.save(raw,"PNG")
        r=await self.c.post(self.base+"/originals?source=scan",headers={"X-Filename":"pair.png"},content=raw.getvalue())
        url=self.base+"/originals/"+r.json()["id"]
        await self.c.put(url+"/segments",json=dict(revision=0,settings={},regions=[
            dict(id=str(i),kind="character",box=[50*i,0,50*i+50,50]) for i in range(2)]))
        for i,t in enumerate("一二"):
            await self.c.put(url+"/annotations/r-"+str(i),json=dict(
                status="confirmed",text=t,revision=0,segment_revision=1))
        r=await self.c.post(self.url,json=dict(text="二一",include_local=True))
        self.assertEqual(r.status_code,200,r.text[:150])
        self.assertEqual([t["target"] for t in r.json()["trace"]],["r-1","r-0"])
        img=Image.open(BytesIO(base64.b64decode(r.json()["png"])))
        self.assertEqual(img.size,(1400,1960))
        # Count ink bands through each glyph, independent of vertical centering.
        for item,count in zip(r.json()["trace"],[2,1],strict=True):
            dark=[img.getpixel((item["x"]+4,y))[0]<100 for y in range(60,145)]
            self.assertEqual(sum(a and not b for a,b in zip(dark,[False]+dark)),count)
        fail=(await self.c.post(self.url,json=dict(text="三三",include_local=True))).json()
        self.assertEqual(fail["missing"],["三"])
        self.assertNotIn("png",fail)
