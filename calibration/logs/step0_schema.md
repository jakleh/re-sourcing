# Step 0 - schema-first inspection

One `$limit=1` call per endpoint. Columns and types come from the `X-SODA2-Fields` / `X-SODA2-Types` response headers (the JSON body omits null fields); samples are the single returned row, verbatim.

## ACRIS Real Property Master (`bnx9-e6tj`)

- Endpoint: https://data.cityofnewyork.us/resource/bnx9-e6tj.json
- Last-Modified: Wed, 09 Dec 2026 14:50:41 GMT; X-SODA2-Truth-Last-Modified: Wed, 09 Dec 2026 14:50:41 GMT
- 14 columns

| column | type | sample |
|---|---|---|
| `document_id` **key** | text | 2026112300527001 |
| `record_type` **key** | text | A |
| `crfn` | text | 2026000332063 |
| `recorded_borough` **key** | number | 1 |
| `doc_type` **key** | text | MTGE |
| `document_date` **key** | floating_timestamp | 2026-11-19T00:00:00.000 |
| `document_amt` **key** | number | 208500 |
| `recorded_datetime` **key** | floating_timestamp | 2026-11-24T00:00:00.000 |
| `modified_date` **key** | floating_timestamp | 2026-11-24T00:00:00.000 |
| `reel_yr` | number | 0 |
| `reel_nbr` | number | 0 |
| `reel_pg` | number | 0 |
| `percent_trans` | number | 0 |
| `good_through_date` **key** | floating_timestamp | 2026-11-30T00:00:00.000 |

## ACRIS Real Property Legals (`8h5j-fqxa`)

- Endpoint: https://data.cityofnewyork.us/resource/8h5j-fqxa.json
- Last-Modified: Wed, 09 Dec 2026 14:37:35 GMT; X-SODA2-Truth-Last-Modified: Wed, 09 Dec 2026 14:37:35 GMT
- 14 columns

| column | type | sample |
|---|---|---|
| `document_id` **key** | text | 2026112200069019 |
| `record_type` **key** | text | L |
| `borough` **key** | number | 2 |
| `block` **key** | number | 3228 |
| `lot` **key** | number | 28 |
| `easement` | text | N |
| `partial_lot` **key** | text | E |
| `air_rights` | text | N |
| `subterranean_rights` | text | N |
| `property_type` **key** | text | OT |
| `street_number` | text |  |
| `street_name` | text |  |
| `unit` | text |  |
| `good_through_date` **key** | floating_timestamp | 2026-11-30T00:00:00.000 |

## ACRIS Real Property Parties (`636b-3b5g`)

- Endpoint: https://data.cityofnewyork.us/resource/636b-3b5g.json
- Last-Modified: Wed, 09 Dec 2026 14:39:31 GMT; X-SODA2-Truth-Last-Modified: Wed, 09 Dec 2026 14:39:31 GMT
- 11 columns

| column | type | sample |
|---|---|---|
| `document_id` **key** | text | 2026110900196001 |
| `record_type` **key** | text | P |
| `party_type` **key** | text | 1 |
| `name` | text | LEE, JHIN ZHENGRONG |
| `address_1` | text |  |
| `address_2` | text |  |
| `country` | text |  |
| `city` | text |  |
| `state` | text |  |
| `zip` **key** | text |  |
| `good_through_date` **key** | floating_timestamp | 2026-11-30T00:00:00.000 |

## Primary Land Use Tax Lot Output (PLUTO) (`64uk-42ks`)

- Endpoint: https://data.cityofnewyork.us/resource/64uk-42ks.json
- Last-Modified: Mon, 23 Nov 2026 20:31:37 GMT; X-SODA2-Truth-Last-Modified: Mon, 23 Nov 2026 20:31:37 GMT
- 108 columns

| column | type | sample |
|---|---|---|
| `borough` **key** | text | QN |
| `block` **key** | number | 8779 |
| `lot` **key** | number | 57 |
| `cd` | number | 413 |
| `ct2010` | number | 1579.01 |
| `cb2010` | number | 5002 |
| `schooldist` | number | 26 |
| `council` | number | 23 |
| `zipcode` **key** | number | 11004 |
| `firecomp` | text | E251 |
| `policeprct` | number | 105 |
| `healtharea` | number | 2170 |
| `sanitboro` **key** | number | 4 |
| `sanitsub` | text | 1C |
| `address` | text | 83-28 268 STREET |
| `zonedist1` | text | R2A |
| `zonedist2` | text |  |
| `zonedist3` | text |  |
| `zonedist4` | text |  |
| `overlay1` | text |  |
| `overlay2` | text |  |
| `spdist1` | text |  |
| `spdist2` | text |  |
| `spdist3` | text |  |
| `ltdheight` | text |  |
| `splitzone` | boolean | False |
| `bldgclass` **key** | text | A1 |
| `landuse` | number | 1 |
| `easements` | number | 0 |
| `ownertype` **key** | text |  |
| `ownername` | text | SINGH, SEWAK |
| `lotarea` **key** | number | 4000 |
| `bldgarea` | number | 1836 |
| `comarea` | number | 0 |
| `resarea` | number | 1836 |
| `officearea` | number | 0 |
| `retailarea` | number | 0 |
| `garagearea` | number | 0 |
| `strgearea` | number | 0 |
| `factryarea` | number | 0 |
| `otherarea` | number | 0 |
| `areasource` | number | 2 |
| `numbldgs` | number | 2 |
| `numfloors` | number | 2.0000000 |
| `unitsres` | number | 1 |
| `unitstotal` | number | 1 |
| `lotfront` **key** | number | 40.0000000 |
| `lotdepth` **key** | number | 100.0000000 |
| `bldgfront` | number | 26.0000000 |
| `bldgdepth` | number | 36.0000000 |
| `ext` | text | G |
| `proxcode` | number | 1 |
| `irrlotcode` **key** | boolean | False |
| `lottype` **key** | number | 5 |
| `bsmtcode` | number | 2 |
| `assessland` | number | 19140.00000 |
| `assesstot` | number | 70560.00000 |
| `exempttot` | number | 0.00000 |
| `yearbuilt` | number | 1950 |
| `yearalter1` | number | 1996 |
| `yearalter2` | number | 0 |
| `histdist` | text |  |
| `landmark` | text |  |
| `builtfar` | number | 0.46000000000 |
| `residfar` **key** | number | 0.75000000000 |
| `commfar` | number | 0.00000000000 |
| `facilfar` | number | 1.00000000000 |
| `affresfar` | number | 1.00000000000 |
| `mnffar` | number | 0.00000000000 |
| `borocode` **key** | number | 4 |
| `bbl` **key** | number | 4087790057.00000000 |
| `condono` | number |  |
| `tract2010` | number | 157901 |
| `xcoord` | number | 1066927 |
| `ycoord` | number | 208973 |
| `latitude` | number | 40.7398727 |
| `longitude` | number | -73.7016504 |
| `zonemap` | text | 11d |
| `zmcode` | boolean |  |
| `sanborn` | text | 422 056 |
| `taxmap` | number | 43804 |
| `edesignum` | text |  |
| `appbbl` **key** | number |  |
| `appdate` **key** | floating_timestamp |  |
| `plutomapid` **key** | number | 1 |
| `version` | text | 26v3 |
| `sanitdistrict` | number | 13 |
| `healthcenterdistrict` | number | 43 |
| `firm07_flag` | number |  |
| `pfirm15_flag` | number |  |
| `dcpedited` | text |  |
| `notes` | text |  |
| `bct2020` | text | 4157901 |
| `bctcb2020` | text | 41579015002 |
| `mih_opt1` | boolean |  |
| `mih_opt2` | boolean |  |
| `mih_opt3` | boolean |  |
| `mih_opt4` | boolean |  |
| `transitzone` | text | Beyond the Greater Transit Zone |
| `geom` | text |  |
| `basempdate` **key** | text |  |
| `dcasdate` **key** | text |  |
| `edesigdate` **key** | text |  |
| `landmkdate` **key** | text |  |
| `masdate` **key** | text |  |
| `polidate` **key** | text |  |
| `rpaddate` **key** | text |  |
| `zoningdate` **key** | text |  |

## HPD Multiple Dwelling Registrations (`tesw-yqqr`)

- Endpoint: https://data.cityofnewyork.us/resource/tesw-yqqr.json
- Last-Modified: Tue, 01 Dec 2026 20:26:45 GMT; X-SODA2-Truth-Last-Modified: Tue, 01 Dec 2026 20:26:45 GMT
- 16 columns

| column | type | sample |
|---|---|---|
| `registrationid` **key** | number | 139143 |
| `buildingid` **key** | number | 1065 |
| `boroid` **key** | number | 1 |
| `boro` **key** | text | MANHATTAN |
| `housenumber` | text | 235 |
| `lowhousenumber` | text | 235 |
| `highhousenumber` | text | 245 |
| `streetname` | text | EAST 92 STREET |
| `streetcode` | number | 10110 |
| `zip` **key** | text | 10128 |
| `block` **key** | number | 1538 |
| `lot` **key** | number | 21 |
| `bin` | number | 1089874 |
| `communityboard` | number | 8 |
| `lastregistrationdate` **key** | floating_timestamp | 2026-09-27T00:00:00.000 |
| `registrationenddate` **key** | floating_timestamp | 2027-09-01T00:00:00.000 |

## HPD Registration Contacts (`feu5-w2e2`)

- Endpoint: https://data.cityofnewyork.us/resource/feu5-w2e2.json
- Last-Modified: Tue, 01 Dec 2026 20:27:26 GMT; X-SODA2-Truth-Last-Modified: Tue, 01 Dec 2026 20:27:26 GMT
- 15 columns

| column | type | sample |
|---|---|---|
| `registrationcontactid` **key** | number | 13914303 |
| `registrationid` **key** | number | 139143 |
| `type` **key** | text | CorporateOwner |
| `contactdescription` | text | CO-OP |
| `corporationname` | text | RUPPERT HOUSING CO INC |
| `title` | text |  |
| `firstname` | text |  |
| `middleinitial` **key** | text |  |
| `lastname` | text |  |
| `businesshousenumber` | text | 9 |
| `businessstreetname` | text | EAST 38 STREET |
| `businessapartment` | text | 6 FL |
| `businesscity` | text | NEW YORK |
| `businessstate` | text | NY |
| `businesszip` **key** | text | 10016 |

## DOB ECB Violations (`6bgk-3dad`)

- Endpoint: https://data.cityofnewyork.us/resource/6bgk-3dad.json
- Last-Modified: Sun, 13 Dec 2026 18:43:40 GMT; X-SODA2-Truth-Last-Modified: Sun, 13 Dec 2026 18:43:40 GMT
- 46 columns

| column | type | sample |
|---|---|---|
| `isn_dob_bis_extract` | text | 191496 |
| `ecb_violation_number` | text | 38200385N |
| `ecb_violation_status` | text | RESOLVE |
| `dob_violation_number` | text | 021709E614C02 |
| `bin` | text | 3341749 |
| `boro` **key** | text | 3 |
| `block` **key** | text | 01588 |
| `lot` **key** | text | 0001 |
| `hearing_date` **key** | text | 20090413 |
| `hearing_time` **key** | text | 830 |
| `served_date` **key** | text | 20090217 |
| `issue_date` **key** | text | 20090217 |
| `severity` | text | CLASS - 3 |
| `violation_type` **key** | text | Elevators |
| `respondent_name` | text | VERNON AVE HOUSES |
| `respondent_house_number` | text | 721 |
| `respondent_street` | text | WILLOUGHBY AVENUE |
| `respondent_city` | text | NY |
| `respondent_zip` **key** | text | 11206 |
| `violation_description` | text | 97X07.97XRESTORE TO SERVICE |
| `penality_imposed` | number | 0 |
| `amount_paid` **key** | number | 0 |
| `balance_due` | number | 0 |
| `infraction_code1` | text | 351 |
| `section_law_description1` | text | 28-301.1                                                     |
| `infraction_code2` | text |  |
| `section_law_description2` | text |  |
| `infraction_code3` | text |  |
| `section_law_description3` | text |  |
| `infraction_code4` | text |  |
| `section_law_description4` | text |  |
| `infraction_code5` | text |  |
| `section_law_description5` | text |  |
| `infraction_code6` | text |  |
| `section_law_description6` | text |  |
| `infraction_code7` | text |  |
| `section_law_description7` | text |  |
| `infraction_code8` | text |  |
| `section_law_description8` | text |  |
| `infraction_code9` | text |  |
| `section_law_description9` | text |  |
| `infraction_code10` | text |  |
| `section_law_description10` | text |  |
| `aggravated_level` | text | NO |
| `hearing_status` | text | CURED/IN-VIO |
| `certification_status` | text | CURE ACCEPTED |

## DOB Violations (`3h2n-5cm9`)

- Endpoint: https://data.cityofnewyork.us/resource/3h2n-5cm9.json
- Last-Modified: Sun, 13 Dec 2026 18:39:05 GMT; X-SODA2-Truth-Last-Modified: Sun, 13 Dec 2026 18:39:05 GMT
- 18 columns

| column | type | sample |
|---|---|---|
| `isn_dob_bis_viol` | text | 24174 |
| `boro` **key** | text | 5 |
| `bin` | text |  |
| `block` **key** | text | 99999 |
| `lot` **key** | text | 99999 |
| `issue_date` **key** | text | 19881031 |
| `violation_type_code` **key** | text | E |
| `violation_number` | text | 1391F/03 |
| `house_number` | text | TEST |
| `street` | text | RECORD |
| `disposition_date` **key** | text |  |
| `disposition_comments` | text | DELETED BY CES ON 06/21/91 BECAUSE TEST RECORD |
| `device_number` | text | 5P182 |
| `description` | text | (51) CLEAN INSTALLED (52) MARK EACH FLOOR# |
| `ecb_number` | text |  |
| `number` | text | V103188E1391F/03 |
| `violation_category` | text | V-DOB VIOLATION - ACTIVE |
| `violation_type` **key** | text | E-ELEVATOR                                                   |

## HPD Housing Maintenance Code Violations (`wvxf-dwi5`)

- Endpoint: https://data.cityofnewyork.us/resource/wvxf-dwi5.json
- Last-Modified: Mon, 14 Dec 2026 17:22:58 GMT; X-SODA2-Truth-Last-Modified: Mon, 14 Dec 2026 17:22:58 GMT
- 41 columns

| column | type | sample |
|---|---|---|
| `violationid` **key** | number | 10081311 |
| `buildingid` **key** | number | 375411 |
| `registrationid` **key** | number | 306067 |
| `boroid` **key** | number | 3 |
| `boro` **key** | text | BROOKLYN |
| `housenumber` | text | 22 FRONT |
| `lowhousenumber` | text | 22 FRON |
| `highhousenumber` | text | 22 FRONT |
| `streetname` | text | STAGG STREET |
| `streetcode` | text | 80930 |
| `zip` **key** | text | 11206 |
| `apartment` | text | 5 |
| `story` | text | 3 |
| `block` **key** | number | 3031 |
| `lot` **key** | number | 15 |
| `class` **key** | text | C |
| `inspectiondate` **key** | floating_timestamp | 2013-12-30T00:00:00.000 |
| `approveddate` **key** | floating_timestamp | 2014-01-04T00:00:00.000 |
| `originalcertifybydate` **key** | floating_timestamp | 2014-01-19T00:00:00.000 |
| `originalcorrectbydate` **key** | floating_timestamp | 2014-01-14T00:00:00.000 |
| `newcertifybydate` **key** | floating_timestamp |  |
| `newcorrectbydate` **key** | floating_timestamp |  |
| `certifieddate` **key** | floating_timestamp |  |
| `ordernumber` | text | 510 |
| `novid` **key** | number | 4752579 |
| `novdescription` | text | § 27-2005 ADM CODE & 309 M/D LAW ABATE THE NUISANCE CONSISTI |
| `novissueddate` **key** | floating_timestamp | 2014-01-06T00:00:00.000 |
| `currentstatusid` **key** | number | 19 |
| `currentstatus` | text | VIOLATION CLOSED |
| `currentstatusdate` **key** | floating_timestamp | 2014-01-25T00:00:00.000 |
| `novtype` **key** | text | Original |
| `violationstatus` | text | Close |
| `rentimpairing` | text | N |
| `latitude` | text |  |
| `longitude` | text |  |
| `communityboard` | text |  |
| `councildistrict` | text |  |
| `censustract` | text |  |
| `bin` | text |  |
| `bbl` **key** | text |  |
| `nta` | text |  |
