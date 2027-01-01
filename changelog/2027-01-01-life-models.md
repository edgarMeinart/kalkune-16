# The models of the small life of the map

Date: 2027-01-01.

Two scripts make the models for the module `life` of the new game (`Kalkune`). This page does not load them.

- `blender/build_life_props.py`: a swing, a village well with a crank and a bucket, a transistor radio, a bottle of propane (whole and burst), a chopping block, a clothes line with six pieces of cloth, a letter, a photograph, a school book, a newspaper, three leaves. One picture of 2048 px has all the colours, 14 800 triangles in 27 meshes.
- `blender/build_life_animals.py`: a hooded crow, a tabby cat and a village dog. They have no skeleton: each pose is a mesh (22 of the crow and 5 for far away, 15 of the cat, 16 of the dog). The colours are in the vertices.

The numbers of each mesh are in the log of the script; it fails when a mesh has more triangles than its limit.

![](img/2027-01-01-life-models/props.webp)

![](img/2027-01-01-life-models/animals.webp)
