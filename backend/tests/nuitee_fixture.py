"""Local Nuitée v3 contract double used by the backend and browser tests."""

from uuid import uuid4


class HotelService:
    def __init__(self):
        self.offers = {}
        self.sessions = {}
        self.bookings = {}

    async def request(self, method, path, *, data=None, params=None, booking_api=False):
        if path == "/data/hotels":
            assert method == "GET" and params["hotelIds"]
            return {
                "data": [
                    dict(id=hid, facilityIds=[1 if hid == "lp1" else 2])
                    for hid in params["hotelIds"].split(",")
                ]
            }
        if path == "/data/facilities":
            return {
                "data": [
                    {"facility_id": 1, "facility": "Wi-Fi"},
                    {"facility_id": 2, "facility": "Swimming pool"},
                ]
            }
        if path == "/hotels/rates":
            assert method == "POST" and not booking_api
            assert data["guestNationality"] and data["occupancies"] and data["currency"]
            if "hotelIds" not in data:
                assert data.get("iataCode") or (
                    data.get("cityName") and data.get("countryCode")
                )
            hotels, inventory = [], []
            for hid, name, price in [
                ("lp1", "Maison Test", 300),
                ("lp2", "Jardin Test", 380),
            ]:
                if hid not in data.get("hotelIds", ["lp1", "lp2"]):
                    continue
                offer_id = "provider-offer-" + uuid4().hex
                money = {"amount": price, "currency": data["currency"]}
                rates = [
                    {
                        "name": "Double",
                        "boardName": "Petit déjeuner",
                        "occupancyNumber": i,
                        "paymentTypes": ["NUITEE_PAY"],
                        "retailRate": {"taxesAndFees": []},
                    }
                    for i, _ in enumerate(data["occupancies"], 1)
                ]
                offer = {"offerId": offer_id, "offerRetailRate": money, "rates": rates}
                self.offers[offer_id] = dict(
                    hotelId=hid,
                    checkin=data["checkin"],
                    checkout=data["checkout"],
                    currency=data["currency"],
                    price=price,
                    roomTypes=[{"rates": rates}],
                )
                hotels.append(dict(id=hid, name=name, address="Centre", rating=8.7))
                inventory.append(dict(hotelId=hid, roomTypes=[offer]))
            return {"data": inventory, "hotels": hotels, "sandbox": True}
        assert booking_api
        if method == "POST" and path == "/rates/prebook":
            assert data["usePaymentSdk"] is False
            id = "pre-" + uuid4().hex
            info = dict(
                self.offers[data["offerId"]], prebookId=id, offerId=data["offerId"]
            )
            self.sessions[id] = info
            return {"data": info}
        if method == "POST" and path == "/rates/book":
            pre = self.sessions[data["prebookId"]]
            assert data["payment"] == {"method": "ACC_CREDIT_CARD"}
            assert [g["occupancyNumber"] for g in data["guests"]] == list(
                range(1, 1 + len(pre["roomTypes"][0]["rates"]))
            )
            assert all(
                g["email"] and g["firstName"] and g["lastName"] for g in data["guests"]
            )
            id = "hotel-" + uuid4().hex
            record = dict(
                pre,
                bookingId=id,
                clientReference=data["clientReference"],
                hotelConfirmationCode="STAYREF",
                status="CONFIRMED",
                hotel={"hotelId": pre["hotelId"], "name": "Maison Test"},
                bookedRooms=data["guests"],
            )
            self.bookings[id] = record
            return {"data": record, "sandbox": True}
        if method == "GET" and path.startswith("/bookings/"):
            return {"data": self.bookings[path.split("/")[-1]]}
        raise AssertionError((method, path))
