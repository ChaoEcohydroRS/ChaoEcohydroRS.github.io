---
title: Teaching and mentoring
description: Teaching approach, courses, teaching experience, and mentoring of Chao Wang at UNC-Chapel Hill.
---

## Approach

Students learn geospatial data science most efficiently when the connections between
concepts, methods, and applications are clear. I begin each unit with a real task, such as
predicting urban flood risk, estimating vegetation structure from several sensors, or tracking
wetland change through time. Students then work through the same sequence each time: clarify
the decision the analysis serves, evaluate the data and its spatial dependence, choose or
adapt a method, implement it with good software practice, validate it, and say what the result
supports and where it can fail.

Reproducibility is part of every assignment. Students document assumptions, organize data and
metadata, use version control, and design train and test splits that respect spatial
autocorrelation. Early in a course I provide documentation, starter templates, and guided
exercises. As students gain confidence I reduce the scaffolding.

## Courses I am prepared to teach

- Introduction to spatial data science
- Geographic information science
- Remote sensing of the environment, introductory and advanced
- Geographic information analysis and GIS programming

## Courses I would develop

- **GeoAI: machine and deep learning for geospatial data.** Supervised learning for mapping, semantic segmentation and object detection, spatiotemporal modeling, interpretability, spatial validation, and uncertainty.
- **High-performance geospatial computing.** Cloud platforms such as Google Earth Engine, parallel and GPU processing on research computing clusters, cloud-native data formats, and workflow design for regional to global analysis.
- **Multi-sensor remote sensing: SAR, lidar, and imaging spectroscopy.** Physical principles of each sensor, co-registration and harmonization, data fusion, and uncertainty propagation.

## Teaching experience

- Invited lecture in GEOG 237 at UNC-Chapel Hill, October 2026: Watching Forests from Above: Remote Sensing for Forest Resource Monitoring
- Guest lectures at UNC-Chapel Hill: Google Earth Engine in GEOG 567 (2025), leaf area index from optical remote sensing (2023), remote sensing of water surface elevation (2022)
- Guest lecture at Southern Methodist University: remote sensing for flooding and wetland analysis (2024)
- Teaching assistant at the University of Puerto Rico: Advanced Spatial Analysis (2019), Environmental Modeling and Geospatial Analysis (2018)
- Workshop at the University of Puerto Rico: Google Earth Engine for land and vegetation analysis (2018)

## Examples from my Google Earth Engine lecture

I opened my 2025 guest lecture in GEOG 567 with a dinosaur animation to get the students'
attention. I then showed how scientists use the same technique to track a drifting iceberg.
The script that makes each animation is linked in its caption.

<!-- The animations, their still frames and the scripts are in public/teaching/. -->
<figure>
<picture>
<source srcset="dinosaur_as_satellite_image_still.webp" media="(prefers-reduced-motion: reduce)" />
<img src="dinosaur_as_satellite_image.gif" alt="A pixel drawing of an orange dinosaur walks from west to east across a satellite picture of North Carolina." width="720" height="320" loading="lazy" decoding="async" />
</picture>
<figcaption>A dinosaur loaded into Google Earth Engine as if it were a satellite image. The drawing is a grid of 46 by 26 numbers. Map coordinates place it over North Carolina, and each frame moves it 28 km east. This is my version of an animation shared in the Earth Engine community. Background: NASA MODIS. <a href="https://github.com/ChaoEcohydroRS/ChaoEcohydroRS.github.io/blob/main/public/teaching/dinosaur_as_satellite_image.py">Python script</a>.<span class="play"> <a href="dinosaur_as_satellite_image.gif">Play the animation</a>.</span></figcaption>
</figure>

<figure>
<picture>
<source srcset="a74_iceberg_sentinel1_still.webp" media="(prefers-reduced-motion: reduce)" />
<img src="a74_iceberg_sentinel1.gif" alt="Radar images in which iceberg A-74 rotates around the western tip of the Brunt Ice Shelf and drifts away along the coast." width="540" height="540" loading="lazy" decoding="async" />
</picture>
<figcaption>Iceberg A-74 swings around the western tip of Antarctica’s Brunt Ice Shelf in 15 Sentinel-1 radar passes, 14 July to 14 September 2021. Radar sees through cloud and the polar night. I rebuilt this sequence in Google Earth Engine after an <a href="https://www.esa.int/media/a-74-iceberg-near-collision-with-brunt-ice-shelf">animation published by the European Space Agency</a>. Contains modified Copernicus Sentinel data (2021). <a href="https://github.com/ChaoEcohydroRS/ChaoEcohydroRS.github.io/blob/main/public/teaching/a74_iceberg_sentinel1.py">Python script</a>.<span class="play"> <a href="a74_iceberg_sentinel1.gif">Play the animation</a>.</span></figcaption>
</figure>

## Mentoring

At UNC I currently co-advise one MS student, advise three undergraduate researchers, and
serve on two PhD committees. Three MS students whom I co-advised or mentored have completed
their degrees. Former mentees have presented at the AGU Fall Meeting, and two are authors of
2026 papers in *Landscape Ecology*, one as first author.

At the start of a project, the student and I agree on goals, expected products, and
authorship. Early on I give detailed guidance on methods and coding practice. As the student
gains experience I move to open-ended questions and leave more of the decisions to them. I
adjust the amount of structure to each student and to each stage of a project.
