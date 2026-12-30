import unittest
from io import BytesIO
from tempfile import TemporaryDirectory

from PIL import Image
from test_backend import running_client


class SamplesTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.client = await self.enterAsyncContext(running_client(tmp.name))
        writer = (await self.client.post("/api/writers", json={"name":"Lin"})).json()
        self.root = "/api/writers/" + writer["writer_id"] + "/profiles"
        self.base = await self.profile("daily")

    async def profile(self, style):
        result = await self.client.post(self.root, json={"language":"zh-CN","style":style})
        return self.root + "/" + result.json()["profile_id"]

    async def inventory(self):
        response = await self.client.get(self.base + "/samples")
        self.assertEqual(response.status_code, 200)
        self.assertIn("no-store",response.headers["cache-control"])
        return response.json()

    async def test_ink_revisions_and_isolation(self):
        self.assertEqual(await self.inventory(), [])
        result = await self.client.post(self.base+"/ink", json={
            "text":"小","scripts":["Hani"],"consent_ref":"self","devices":["mouse"],
            "trajectory":[[{"x":1,"y":2,"t_ms":0}]]})
        url = self.base + "/ink/" + result.json()["id"]
        sample, = await self.inventory()
        self.assertEqual((sample["status"],sample["source"]),("pending","canvas"))
        self.assertNotIn("trajectory",sample)
        edit = dict(status="confirmed",text="少",revision=0,segment_revision=0)
        revision = (await self.client.put(url+"/annotations/page",json=edit)).json()
        self.assertEqual((await self.inventory())[0]["text"],"少")
        await self.client.put(url+"/annotations/page", json=edit|revision|{"status":"excluded","note":"污损"})
        self.assertEqual((await self.inventory())[0]["status"],"excluded")
        other = await self.profile("formal")
        self.assertEqual((await self.client.get(other+"/samples")).json(),[])
        self.assertEqual((await self.client.get("/api/writers/other/profiles/"+other.split("/")[-1]+"/samples")).status_code,404)
        await self.client.delete(url)
        self.assertEqual(await self.inventory(),[])

    async def test_regions_and_stale(self):
        raw=BytesIO()
        Image.new("L",(50,50),255).save(raw,"PNG")
        res = await self.client.post(self.base+"/originals?source=photo",
            content=raw.getvalue(),headers={"X-Filename":"test.png"})
        url=self.base+"/originals/"+res.json()["id"]
        recipe=dict(revision=0,settings={},regions=[
            dict(id="a",kind="line",box=[1,1,45,45]),
            dict(id="b",kind="character",parent="a",box=[2,2,10,10])])
        await self.client.put(url+"/segments",json=recipe)
        await self.client.put(url+"/annotations/r-b",json=dict(
            status="confirmed",text="少",revision=0,segment_revision=1))
        samples=await self.inventory()
        self.assertEqual([s["parent"] for s in samples],[None,"page","r-a"])
        self.assertEqual(samples[2]["status"],"confirmed")
        self.assertEqual(samples[0]["source"],"photo")
        self.assertNotIn("image",samples[0])
        recipe["revision"]=1
        recipe["regions"][1]["box"][0]=3
        await self.client.put(url+"/segments",json=recipe)
        changed=(await self.inventory())[2]
        self.assertEqual((changed["status"],changed["stale"]),("draft",True))
