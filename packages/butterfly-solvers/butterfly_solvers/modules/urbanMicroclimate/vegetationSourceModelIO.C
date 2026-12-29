/*---------------------------------------------------------------------------*\
  =========                 |
  \\      /  F ield         | OpenFOAM: The Open Source CFD Toolbox
   \\    /   O peration     | Website:  https://openfoam.org
    \\  /    A nd           |
     \\/     M anipulation  |
\*---------------------------------------------------------------------------*/

#include "vegetationSourceModel.H"
#include "Time.H"

void Foam::solvers::vegetationSourceModel::read()
{
    IOobject io
    (
        "vegetationProperties",
        mesh_.time().constant(),
        mesh_,
        IOobject::READ_IF_PRESENT,
        IOobject::NO_WRITE,
        false
    );

    if (!io.headerOk())
    {
        Info<< "vegetationModel not active: vegetationProperties not found"
            << endl;
        return;
    }

    IOdictionary dict(io);
    const word modelType =
        dict.lookupOrDefault<word>("vegetationModel", "none");

    if (modelType == "none")
    {
        Info<< "Selecting vegetationModel none" << endl;
        return;
    }

    if (modelType != "simplifiedVegetation")
    {
        FatalErrorInFunction
            << "Unknown vegetationModel type " << modelType << nl << nl
            << "Valid vegetationModel types are: none simplifiedVegetation"
            << exit(FatalError);
    }

    if (!dict.found("features"))
    {
        Info<< "Selecting vegetationModel " << modelType
            << " with 0 patch mapping(s)" << endl;
        return;
    }

    const dictionary& featuresDict = dict.subDict("features");
    const wordList featureNames(featuresDict.toc());

    forAll(featureNames, featurei)
    {
        const dictionary& featureDict =
            featuresDict.subDict(featureNames[featurei]);
        const wordList patchNames(featureDict.lookup("patches"));
        const scalar height = featureDict.lookupOrDefault<scalar>("height", 3);
        const scalar leafAreaIndex =
            featureDict.lookupOrDefault<scalar>("leafAreaIndex", 3);
        const scalar moistureAvailability =
            featureDict.lookupOrDefault<scalar>("moistureAvailability", 0.5);

        if (height <= 0 || leafAreaIndex <= 0)
        {
            FatalErrorInFunction
                << "vegetationProperties feature " << featureNames[featurei]
                << " must use positive height and leafAreaIndex"
                << exit(FatalError);
        }

        if (moistureAvailability < 0 || moistureAvailability > 1)
        {
            FatalErrorInFunction
                << "vegetationProperties feature " << featureNames[featurei]
                << " moistureAvailability must be between 0 and 1"
                << exit(FatalError);
        }

        forAll(patchNames, patchi)
        {
            const label boundaryPatchi =
                mesh_.boundaryMesh().findIndex(patchNames[patchi]);

            if (boundaryPatchi == -1)
            {
                FatalErrorInFunction
                    << "vegetationProperties references missing patch "
                    << patchNames[patchi] << " for feature "
                    << featureNames[featurei]
                    << exit(FatalError);
            }

            patchIds_.append(boundaryPatchi);
            heights_.append(height);
            leafAreaIndices_.append(leafAreaIndex);
            moistureAvailabilities_.append(moistureAvailability);
        }
    }

    active_ = patchIds_.size() > 0;
    Info<< "Selecting vegetationModel " << modelType
        << " with " << patchIds_.size() << " patch mapping(s)" << endl;
}


// ************************************************************************* //
